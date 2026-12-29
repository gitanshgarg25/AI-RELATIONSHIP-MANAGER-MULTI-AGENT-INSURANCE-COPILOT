"""Configurable embedding providers for the RAG vector store.

Default provider 'local_hybrid' produces deterministic L2-normalized dense vectors
using hashed word unigrams/bigrams, character n-grams, and insurance domain synonym
expansion so the entire RAG pipeline works offline with zero model downloads.
External providers ('sentence_transformers' and 'openai') are supported when configured.
"""

import hashlib
import math
import re
from abc import ABC, abstractmethod
from collections import Counter
from typing import Dict, List

import httpx

from app.config.logging_config import get_logger
from app.config.settings import Settings

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "will", "would", "could", "should", "have", "has", "had", "not", "but",
    "can", "you", "your", "our", "their", "about", "what", "which", "when",
    "where", "who", "how", "does", "did", "into", "under", "over", "after",
    "before", "also", "may", "such", "any", "all", "per", "its", "been",
}

# Lightweight insurance synonym expansion to improve local semantic recall
_DOMAIN_SYNONYMS: Dict[str, List[str]] = {
    "ped": ["preexisting", "pre", "existing", "disease", "condition"],
    "preexisting": ["ped", "pre", "existing", "disease", "waiting"],
    "ncb": ["claim", "bonus", "discount"],
    "idv": ["insured", "declared", "value", "vehicle"],
    "copay": ["co", "pay", "copayment", "share"],
    "copayment": ["copay", "co", "pay", "share"],
    "maternity": ["pregnancy", "childbirth", "newborn", "delivery"],
    "pregnancy": ["maternity", "childbirth", "delivery"],
    "room": ["rent", "hospital", "single", "icu", "bed"],
    "zero": ["depreciation", "zerodep", "bumper"],
    "depreciation": ["zerodep", "parts", "motor"],
    "suicide": ["selfharm", "exclusion", "term"],
    "cashless": ["network", "hospital", "garage", "claim", "preauth"],
    "reimbursement": ["claim", "bills", "settlement"],
    "waiting": ["period", "months", "days", "cooling", "lock"],
    "exclusion": ["excluded", "covered", "not", "payable", "limit"],
    "rider": ["addon", "add", "optional", "benefit"],
    "addon": ["rider", "optional", "cover"],
    "lakh": ["lakhs", "inr", "sum", "insured", "coverage"],
    "crore": ["crores", "inr", "sum", "insured", "coverage"],
    "term": ["life", "death", "nominee", "payout"],
    "motor": ["car", "vehicle", "auto", "thirdparty", "own", "damage"],
    "car": ["motor", "vehicle", "auto", "comprehensive"],
    "health": ["medical", "mediclaim", "hospitalization", "family", "floater"],
}


def tokenize_insurance_text(text: str, expand_synonyms: bool = True) -> List[str]:
    lowered = text.lower().replace("pre-existing", "preexisting").replace("co-pay", "copay")
    lowered = lowered.replace("zero-dep", "zerodep").replace("zero dep", "zerodep")
    lowered = lowered.replace("add-on", "addon").replace("third-party", "thirdparty")
    raw_tokens = [t for t in _TOKEN_RE.findall(lowered) if len(t) > 1 and t not in _STOPWORDS]
    if not expand_synonyms:
        return raw_tokens
    expanded = list(raw_tokens)
    for tok in raw_tokens:
        if tok in _DOMAIN_SYNONYMS:
            expanded.extend(_DOMAIN_SYNONYMS[tok])
    return expanded


class BaseEmbedder(ABC):
    provider_name: str = "base"

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]


class LocalHybridEmbedder(BaseEmbedder):
    """Deterministic feature-hashed dense embedder (384 dims) with domain expansion."""

    provider_name = "local_hybrid"

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _hash_feature(self, feature: str) -> tuple[int, float]:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, byteorder="big", signed=False)
        idx = val % self.dim
        sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
        return idx, sign

    def _embed_single(self, text: str) -> List[float]:
        tokens = tokenize_insurance_text(text, expand_synonyms=True)
        vec = [0.0] * self.dim
        if not tokens:
            return vec

        counts = Counter(tokens)
        # Word unigrams (log-tf weighted)
        for tok, freq in counts.items():
            idx, sign = self._hash_feature(f"w:{tok}")
            vec[idx] += sign * (1.0 + math.log(freq))

        # Word bigrams
        for i in range(len(tokens) - 1):
            idx, sign = self._hash_feature(f"bg:{tokens[i]}_{tokens[i+1]}")
            vec[idx] += sign * 0.7

        # Character 4-grams for typo/morphology resilience
        joined = " ".join(tokenize_insurance_text(text, expand_synonyms=False))
        for i in range(0, max(len(joined) - 3, 0)):
            ng = joined[i : i + 4]
            if " " not in ng:
                idx, sign = self._hash_feature(f"c4:{ng}")
                vec[idx] += sign * 0.15

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_single(t) for t in texts]


class SentenceTransformerEmbedder(BaseEmbedder):
    provider_name = "sentence_transformers"

    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model = SentenceTransformer(model_name)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vectors]


class OpenAIEmbedder(BaseEmbedder):
    provider_name = "openai"

    def __init__(self, api_key: str, model: str = "text-embedding-3-small") -> None:
        self._api_key = api_key
        self._model = model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self._model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
        data_sorted = sorted(data, key=lambda x: x["index"])
        return [item["embedding"] for item in data_sorted]


def create_embedder(settings: Settings) -> BaseEmbedder:
    """Create configured embedding provider with safe fallback to local_hybrid."""
    choice = settings.embedding_provider
    if choice == "sentence_transformers":
        try:
            return SentenceTransformerEmbedder(settings.sentence_transformer_model)
        except Exception as exc:
            logger.warning(
                f"Falling back to local_hybrid embeddings; sentence_transformers failed: {exc}"
            )
    elif choice == "openai":
        if settings.openai_api_key.strip():
            try:
                return OpenAIEmbedder(settings.openai_api_key)
            except Exception as exc:
                logger.warning(f"Falling back to local_hybrid embeddings; openai failed: {exc}")
        else:
            logger.warning("OPENAI_API_KEY not set; falling back to local_hybrid embeddings.")
    return LocalHybridEmbedder()
