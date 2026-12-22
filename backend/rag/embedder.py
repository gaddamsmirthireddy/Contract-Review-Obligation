"""
rag/embedder.py
───────────────
Embedding generation for the RAG pipeline.

Default:  Sentence Transformers (local, no API key required).
Optional: Any API-based embedding model (configured via .env).

The embedder is a singleton — the model is loaded once and reused across
all calls to avoid repeated disk I/O.

Public API:
  embed_texts(texts: list[str]) -> list[list[float]]
  embed_text(text: str)         -> list[float]
  get_embedding_dim()           -> int
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Union

import numpy as np
from loguru import logger

# ── Configuration ─────────────────────────────────────────────────────────────
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBEDDING_BATCH_SIZE = 64  # process this many texts per encode() call


# ── Model singleton ───────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _get_model():
    """Load and cache the Sentence Transformers model (once per process)."""
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "sentence-transformers is not installed. "
            "Run: pip install sentence-transformers"
        ) from exc

    logger.info(f"Loading embedding model: '{EMBEDDING_MODEL}' ...")
    model = SentenceTransformer(EMBEDDING_MODEL)
    logger.info(
        f"Embedding model loaded. Dimension: {model.get_sentence_embedding_dimension()}"
    )
    return model


# ── Public API ────────────────────────────────────────────────────────────────

def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of text strings.

    Args:
        texts: List of strings to embed.

    Returns:
        List of embedding vectors (each is a list[float]).

    Raises:
        ValueError: if texts is empty.
    """
    if not texts:
        raise ValueError("embed_texts received an empty list.")

    model = _get_model()
    logger.debug(f"Embedding {len(texts)} texts in batches of {EMBEDDING_BATCH_SIZE}.")

    # encode() with show_progress_bar=False to keep logs clean
    embeddings: np.ndarray = model.encode(
        texts,
        batch_size=EMBEDDING_BATCH_SIZE,
        show_progress_bar=False,
        normalize_embeddings=True,  # unit-length → cosine similarity = dot product
        convert_to_numpy=True,
    )
    return embeddings.tolist()


def embed_text(text: str) -> list[float]:
    """
    Embed a single string.

    Args:
        text: The string to embed.

    Returns:
        Embedding vector as list[float].
    """
    return embed_texts([text])[0]


def get_embedding_dim() -> int:
    """Return the dimension of the current embedding model's output vectors."""
    return _get_model().get_sentence_embedding_dimension()


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """
    Compute cosine similarity between two embedding vectors.
    Both vectors should already be L2-normalised (which embed_texts does by default).
    In that case this is simply the dot product.
    """
    a = np.array(vec_a, dtype=np.float32)
    b = np.array(vec_b, dtype=np.float32)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))

