"""Safe document ingestion, hashing, deduplication, and vector indexing service."""

import hashlib
import re
import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.models.entities import AuditLog, DocumentRecord
from app.rag.chunker import chunk_pages
from app.rag.extractor import DocumentExtractionError, extract_pages
from app.rag.vector_store import PolicyVectorStore, get_vector_store

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(raw_name: str) -> str:
    base = Path(raw_name).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "document.txt"


def index_document_file(
    db: Session,
    file_path: Path,
    title: Optional[str] = None,
    category: str = "general",
    is_synthetic: bool = False,
    vector_store: Optional[PolicyVectorStore] = None,
    settings: Optional[Settings] = None,
    display_filename: Optional[str] = None,
) -> DocumentRecord:
    """Validate, extract, chunk, embed, and record a policy document."""
    cfg = settings or get_settings()
    store = vector_store or get_vector_store()

    content_bytes = file_path.read_bytes()
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    existing = db.query(DocumentRecord).filter(DocumentRecord.content_hash == content_hash).first()
    if existing:
        return existing

    pages = extract_pages(
        file_path,
        max_size_bytes=cfg.max_upload_size_mb * 1024 * 1024,
        allowed_extensions=cfg.allowed_upload_extensions,
    )

    clean_name = sanitize_filename(display_filename or file_path.name)
    doc_title = (title or Path(clean_name).stem.replace("_", " ").replace("-", " ")).strip().title()
    doc_id = str(uuid.uuid4())
    chunks = chunk_pages(
        pages=pages,
        document_name=clean_name,
        title=doc_title,
        category=category if category in {"health", "term", "motor", "general"} else "general",
        doc_id_prefix=doc_id[:8],
        chunk_size=cfg.rag_chunk_size,
        chunk_overlap=cfg.rag_chunk_overlap,
    )
    if not chunks:
        raise DocumentExtractionError("Document produced zero indexable chunks.")

    store.add_chunks(chunks)

    record = DocumentRecord(
        id=doc_id,
        filename=clean_name,
        title=doc_title,
        category=category if category in {"health", "term", "motor", "general"} else "general",
        file_type=file_path.suffix.lower().lstrip("."),
        file_size_bytes=len(content_bytes),
        page_count=len(pages),
        chunk_count=len(chunks),
        content_hash=content_hash,
        storage_path=str(file_path),
        embedding_provider=store.embedder.provider_name,
        is_synthetic=is_synthetic,
        status="indexed",
    )
    db.add(record)
    db.add(
        AuditLog(
            actor="document_service",
            action="document_indexed",
            entity_type="document",
            entity_id=doc_id,
            details={"filename": clean_name, "chunks": len(chunks), "category": record.category},
        )
    )
    db.commit()
    db.refresh(record)
    return record


def save_and_index_upload(
    db: Session,
    original_filename: str,
    content_bytes: bytes,
    title: Optional[str] = None,
    category: str = "general",
    is_synthetic: bool = False,
    settings: Optional[Settings] = None,
    vector_store: Optional[PolicyVectorStore] = None,
) -> DocumentRecord:
    """Persist an uploaded file safely and index it into the RAG store."""
    cfg = settings or get_settings()
    cfg.ensure_directories()

    safe_name = sanitize_filename(original_filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in [e.lower() for e in cfg.allowed_upload_extensions]:
        raise DocumentExtractionError(
            f"File extension '{ext}' not allowed. Allowed: {', '.join(cfg.allowed_upload_extensions)}"
        )
    max_bytes = cfg.max_upload_size_mb * 1024 * 1024
    if len(content_bytes) > max_bytes:
        raise DocumentExtractionError(f"File exceeds {cfg.max_upload_size_mb} MB limit.")
    if len(content_bytes) == 0:
        raise DocumentExtractionError("Uploaded file is empty.")

    target = Path(cfg.upload_dir) / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    target.write_bytes(content_bytes)
    try:
        record = index_document_file(
            db=db,
            file_path=target,
            title=title,
            category=category,
            is_synthetic=is_synthetic,
            vector_store=vector_store,
            settings=cfg,
            display_filename=safe_name,
        )
        # Avoid keeping duplicate uploaded copies on disk when content hash matched an existing record
        if Path(record.storage_path).resolve() != target.resolve() and target.exists():
            target.unlink(missing_ok=True)
        return record
    except Exception:
        if target.exists():
            target.unlink(missing_ok=True)
        raise
