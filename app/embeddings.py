"""Embedding backends. All return L2-normalised vectors of settings.embedding_dim."""
import hashlib
import math
import re
from functools import lru_cache

from .config import settings

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # bge convention


def _hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic bag-of-words hashing. NOT semantic; for tests/offline demos only."""
    v = [0.0] * dim
    for tok in re.findall(r"\w+", text.lower()):
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        v[h % dim] += 1.0 if (h >> 64) & 1 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


@lru_cache(maxsize=1)
def _fastembed():
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=settings.embedding_model)


@lru_cache(maxsize=1)
def _openai():
    from openai import OpenAI
    return OpenAI(api_key=settings.openai_api_key)


def _embed(texts: list[str]) -> list[list[float]]:
    b = settings.embedding_backend
    if b == "hash":
        return [_hash_embed(t, settings.embedding_dim) for t in texts]
    if b == "openai":
        resp = _openai().embeddings.create(
            model="text-embedding-3-small", input=texts, dimensions=settings.embedding_dim)
        return [d.embedding for d in resp.data]
    return [v.tolist() for v in _fastembed().embed(texts)]


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts)


def embed_query(text: str) -> list[float]:
    prefix = QUERY_PREFIX if settings.embedding_backend == "fastembed" else ""
    return _embed([prefix + text])[0]
