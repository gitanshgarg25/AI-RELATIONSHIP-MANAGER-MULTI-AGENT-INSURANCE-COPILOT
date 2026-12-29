"""Vector store abstraction backed by ChromaDB with safe local JSON fallback and hybrid reranking."""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config.logging_config import get_logger
from app.config.settings import Settings, get_settings
from app.rag.chunker import DocumentChunk
from app.rag.embeddings import BaseEmbedder, create_embedder, tokenize_insurance_text

logger = get_logger(__name__)


@dataclass
class RetrievedPassage:
    chunk_id: str
    document_name: str
    title: str
    category: str
    page: int
    section: str
    score: float
    passage: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "document_name": self.document_name,
            "title": self.title,
            "category": self.category,
            "page": self.page,
            "section": self.section,
            "score": round(self.score, 4),
            "passage": self.passage,
        }


def _cosine(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _lexical_overlap_score(query: str, text: str, title: str = "", section: str = "") -> float:
    q_tokens = set(tokenize_insurance_text(query, expand_synonyms=False))
    q_expanded = set(tokenize_insurance_text(query, expand_synonyms=True))
    if not q_tokens:
        return 0.0
    d_tokens = set(tokenize_insurance_text(f"{title} {section} {text}", expand_synonyms=True))
    exact_hits = len(q_tokens & d_tokens) / len(q_tokens)
    expanded_hits = len(q_expanded & d_tokens) / max(len(q_expanded), 1)
    # Slight boost if query terms appear directly in section heading or title
    heading_tokens = set(tokenize_insurance_text(f"{title} {section}", expand_synonyms=False))
    heading_hits = len(q_tokens & heading_tokens) / len(q_tokens)
    return min(1.0, 0.55 * exact_hits + 0.30 * expanded_hits + 0.15 * heading_hits)


class PolicyVectorStore:
    """Persistent vector database for insurance policy documents."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_directories()
        self.embedder: BaseEmbedder = create_embedder(self.settings)
        self.backend: str = "local_json"
        self._chroma_collection = None
        self._fallback_path = Path(self.settings.chroma_persist_dir) / "fallback_index.json"
        self._fallback_items: List[Dict[str, Any]] = []

        if self.settings.vector_store_backend == "chroma":
            try:
                import chromadb

                client = chromadb.PersistentClient(path=self.settings.chroma_persist_dir)
                self._chroma_collection = client.get_or_create_collection(
                    name=self.settings.chroma_collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                self.backend = "chroma"
                logger.info(
                    "Initialized ChromaDB persistent vector store",
                    extra={"extra_fields": {"collection": self.settings.chroma_collection_name}},
                )
            except Exception as exc:
                logger.warning(f"ChromaDB unavailable, falling back to local_json store: {exc}")
                self._load_fallback()
        else:
            self._load_fallback()

    def _load_fallback(self) -> None:
        if self._fallback_path.exists():
            try:
                self._fallback_items = json.loads(self._fallback_path.read_text(encoding="utf-8"))
            except Exception:
                self._fallback_items = []
        else:
            self._fallback_items = []

    def _save_fallback(self) -> None:
        self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
        self._fallback_path.write_text(
            json.dumps(self._fallback_items, ensure_ascii=False), encoding="utf-8"
        )

    def add_chunks(self, chunks: List[DocumentChunk]) -> int:
        if not chunks:
            return 0
        texts = [c.text for c in chunks]
        embeddings = self.embedder.embed_documents(texts)
        metadatas = [
            {
                "document_name": c.document_name,
                "title": c.title,
                "category": c.category,
                "page": int(c.page),
                "section": c.section,
            }
            for c in chunks
        ]
        ids = [c.chunk_id for c in chunks]

        if self.backend == "chroma" and self._chroma_collection is not None:
            self._chroma_collection.upsert(
                ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas
            )
            return len(chunks)

        # local_json fallback upsert
        existing = {item["id"]: item for item in self._fallback_items}
        for cid, txt, emb, meta in zip(ids, texts, embeddings, metadatas):
            existing[cid] = {"id": cid, "document": txt, "embedding": emb, "metadata": meta}
        self._fallback_items = list(existing.values())
        self._save_fallback()
        return len(chunks)

    def delete_document(self, document_name: str) -> None:
        if self.backend == "chroma" and self._chroma_collection is not None:
            try:
                self._chroma_collection.delete(where={"document_name": document_name})
            except Exception as exc:
                logger.warning(f"Failed to delete chunks for {document_name}: {exc}")
            return
        self._fallback_items = [
            item
            for item in self._fallback_items
            if item.get("metadata", {}).get("document_name") != document_name
        ]
        self._save_fallback()

    def count(self) -> int:
        if self.backend == "chroma" and self._chroma_collection is not None:
            return int(self._chroma_collection.count())
        return len(self._fallback_items)

    def search(
        self,
        query: str,
        top_k: int = 4,
        category: Optional[str] = None,
        min_score: float = 0.08,
    ) -> List[RetrievedPassage]:
        if not query or not query.strip():
            return []

        q_emb = self.embedder.embed_query(query)
        candidates: List[RetrievedPassage] = []
        fetch_k = max(top_k * 4, 16)

        if self.backend == "chroma" and self._chroma_collection is not None:
            total = self._chroma_collection.count()
            if total == 0:
                return []
            where = {"category": category} if category else None
            try:
                raw = self._chroma_collection.query(
                    query_embeddings=[q_emb],
                    n_results=min(fetch_k, total),
                    where=where,
                    include=["documents", "metadatas", "distances"],
                )
            except Exception as exc:
                logger.warning(f"Chroma filtered query failed; retrying unfiltered: {exc}")
                raw = self._chroma_collection.query(
                    query_embeddings=[q_emb],
                    n_results=min(fetch_k, total),
                    include=["documents", "metadatas", "distances"],
                )
            ids = raw.get("ids", [[]])[0]
            docs = raw.get("documents", [[]])[0]
            metas = raw.get("metadatas", [[]])[0]
            dists = raw.get("distances", [[]])[0]
            for cid, doc, meta, dist in zip(ids, docs, metas, dists):
                if category and meta.get("category") != category:
                    continue
                vec_sim = max(0.0, 1.0 - float(dist))
                lex_sim = _lexical_overlap_score(
                    query, doc, str(meta.get("title", "")), str(meta.get("section", ""))
                )
                combined = 0.50 * vec_sim + 0.50 * lex_sim
                candidates.append(
                    RetrievedPassage(
                        chunk_id=cid,
                        document_name=str(meta.get("document_name", "unknown")),
                        title=str(meta.get("title", "Untitled")),
                        category=str(meta.get("category", "general")),
                        page=int(meta.get("page", 1)),
                        section=str(meta.get("section", "General")),
                        score=combined,
                        passage=doc,
                    )
                )
        else:
            for item in self._fallback_items:
                meta = item.get("metadata", {})
                if category and meta.get("category") != category:
                    continue
                doc = item.get("document", "")
                vec_sim = max(0.0, _cosine(q_emb, item.get("embedding", [])))
                lex_sim = _lexical_overlap_score(
                    query, doc, str(meta.get("title", "")), str(meta.get("section", ""))
                )
                combined = 0.50 * vec_sim + 0.50 * lex_sim
                candidates.append(
                    RetrievedPassage(
                        chunk_id=item["id"],
                        document_name=str(meta.get("document_name", "unknown")),
                        title=str(meta.get("title", "Untitled")),
                        category=str(meta.get("category", "general")),
                        page=int(meta.get("page", 1)),
                        section=str(meta.get("section", "General")),
                        score=combined,
                        passage=doc,
                    )
                )

        candidates.sort(key=lambda p: p.score, reverse=True)
        filtered = [c for c in candidates if c.score >= min_score]
        return filtered[:top_k]


_VECTOR_STORE_INSTANCE: Optional[PolicyVectorStore] = None


def get_vector_store(settings: Optional[Settings] = None) -> PolicyVectorStore:
    global _VECTOR_STORE_INSTANCE
    if _VECTOR_STORE_INSTANCE is None or settings is not None:
        _VECTOR_STORE_INSTANCE = PolicyVectorStore(settings=settings)
    return _VECTOR_STORE_INSTANCE


def reset_vector_store() -> None:
    global _VECTOR_STORE_INSTANCE
    _VECTOR_STORE_INSTANCE = None
