"""
rag/vector_store.py
───────────────────
Vector store abstraction for the RAG pipeline.

Supports ChromaDB (default) and FAISS (optional).
Backend is selected via the VECTOR_STORE env var ("chromadb" | "faiss").

Key design decisions:
  • Every collection / index is namespaced by matter_id to enforce
    strict matter isolation (BRD §7 / Acceptance Criteria).
  • The public interface is backend-agnostic: callers never import
    chromadb or faiss directly.

Public API:
  add_chunks(matter_id, chunks, embeddings)
  search(matter_id, query_embedding, top_k) -> list[SearchResult]
  collection_exists(matter_id) -> bool
  delete_collection(matter_id)
  get_chunk_count(matter_id) -> int
"""

from __future__ import annotations

import os
import pickle
import uuid
from pathlib import Path
from typing import Any

import numpy as np
from loguru import logger

# ── Configuration ─────────────────────────────────────────────────────────────
VECTOR_STORE_BACKEND = os.getenv("VECTOR_STORE", "chromadb").lower()
CHROMA_PERSIST_PATH = os.getenv("CHROMA_PERSIST_PATH", "./chroma_db")
FAISS_PERSIST_PATH = os.getenv("FAISS_PERSIST_PATH", "./faiss_index")

# ── Types ─────────────────────────────────────────────────────────────────────
Chunk = dict[str, Any]


class SearchResult:
    """A single search result returned by the vector store."""

    __slots__ = ("chunk_id", "text", "source", "page", "score",
                 "clause_type", "playbook_version", "metadata")

    def __init__(
        self,
        chunk_id: str,
        text: str,
        source: str,
        page: int | None,
        score: float,
        clause_type: str | None = None,
        playbook_version: str | None = None,
        metadata: dict | None = None,
    ):
        self.chunk_id = chunk_id
        self.text = text
        self.source = source
        self.page = page
        self.score = score
        self.clause_type = clause_type
        self.playbook_version = playbook_version
        self.metadata = metadata or {}

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "source": self.source,
            "page": self.page,
            "score": round(self.score, 4),
            "clause_type": self.clause_type,
            "playbook_version": self.playbook_version,
            "metadata": self.metadata,
        }


# ══════════════════════════════════════════════════════════════════════════════
# ChromaDB Backend
# ══════════════════════════════════════════════════════════════════════════════

class _ChromaBackend:
    """ChromaDB-backed vector store with per-matter collection namespacing."""

    def __init__(self):
        try:
            import chromadb  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "chromadb is not installed. Run: pip install chromadb"
            ) from exc

        Path(CHROMA_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)
        logger.info(f"ChromaDB initialised at '{CHROMA_PERSIST_PATH}'.")

    def _collection_name(self, matter_id: str) -> str:
        # ChromaDB collection names must be [3,63] chars, alphanumeric + hyphen
        safe = matter_id.replace("_", "-").replace(" ", "-")[:50]
        return f"matter-{safe}"

    def _get_or_create(self, matter_id: str):
        import chromadb.utils.embedding_functions as ef  # type: ignore
        # We supply pre-computed embeddings, so use a no-op embedding function
        return self._client.get_or_create_collection(
            name=self._collection_name(matter_id),
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        matter_id: str,
        chunks: list[Chunk],
        embeddings: list[list[float]],
    ) -> None:
        collection = self._get_or_create(matter_id)
        ids = [c["chunk_id"] for c in chunks]
        documents = [c["text"] for c in chunks]
        metadatas = [
            {
                "source": c.get("source", ""),
                "page": str(c.get("page", "")),
                "doc_type": c.get("doc_type", ""),
                "clause_type": c.get("clause_type") or "",
                "playbook_version": c.get("playbook_version") or "",
            }
            for c in chunks
        ]
        # Chroma upsert to handle re-indexing gracefully
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info(
            f"[ChromaDB] Upserted {len(chunks)} chunks → "
            f"collection '{self._collection_name(matter_id)}'."
        )

    def search(
        self,
        matter_id: str,
        query_embedding: list[float],
        top_k: int,
    ) -> list[SearchResult]:
        name = self._collection_name(matter_id)
        try:
            collection = self._client.get_collection(name=name)
        except Exception:
            logger.warning(f"[ChromaDB] Collection '{name}' not found.")
            return []

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        search_results: list[SearchResult] = []
        for doc, meta, dist, id_ in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
            results["ids"][0],
        ):
            # Chroma cosine distance [0,2] → similarity [−1,1]  → rescale to [0,1]
            score = 1.0 - (dist / 2.0)
            search_results.append(
                SearchResult(
                    chunk_id=id_,
                    text=doc,
                    source=meta.get("source", ""),
                    page=int(meta["page"]) if meta.get("page") else None,
                    score=score,
                    clause_type=meta.get("clause_type") or None,
                    playbook_version=meta.get("playbook_version") or None,
                    metadata=meta,
                )
            )
        return search_results

    def collection_exists(self, matter_id: str) -> bool:
        try:
            self._client.get_collection(self._collection_name(matter_id))
            return True
        except Exception:
            return False

    def delete_collection(self, matter_id: str) -> None:
        try:
            self._client.delete_collection(self._collection_name(matter_id))
            logger.info(f"[ChromaDB] Deleted collection for matter '{matter_id}'.")
        except Exception as exc:
            logger.warning(f"[ChromaDB] Could not delete collection: {exc}")

    def get_chunk_count(self, matter_id: str) -> int:
        try:
            col = self._client.get_collection(self._collection_name(matter_id))
            return col.count()
        except Exception:
            return 0


# ══════════════════════════════════════════════════════════════════════════════
# FAISS Backend
# ══════════════════════════════════════════════════════════════════════════════

class _FaissBackend:
    """
    FAISS flat inner-product index (cosine via pre-normalised vectors).
    Persisted as a pair of files:
      {FAISS_PERSIST_PATH}/{matter_id}.index
      {FAISS_PERSIST_PATH}/{matter_id}.meta.pkl
    """

    def __init__(self):
        try:
            import faiss  # type: ignore  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "faiss-cpu is not installed. Run: pip install faiss-cpu"
            ) from exc
        Path(FAISS_PERSIST_PATH).mkdir(parents=True, exist_ok=True)
        logger.info(f"FAISS backend initialised at '{FAISS_PERSIST_PATH}'.")

    def _index_path(self, matter_id: str) -> Path:
        return Path(FAISS_PERSIST_PATH) / f"{matter_id}.index"

    def _meta_path(self, matter_id: str) -> Path:
        return Path(FAISS_PERSIST_PATH) / f"{matter_id}.meta.pkl"

    def _load_index_and_meta(self, matter_id: str):
        import faiss  # type: ignore
        idx_path = self._index_path(matter_id)
        meta_path = self._meta_path(matter_id)
        if idx_path.exists() and meta_path.exists():
            index = faiss.read_index(str(idx_path))
            with open(meta_path, "rb") as f:
                meta_list = pickle.load(f)
            return index, meta_list
        return None, []

    def add_chunks(
        self,
        matter_id: str,
        chunks: list[Chunk],
        embeddings: list[list[float]],
    ) -> None:
        import faiss  # type: ignore

        dim = len(embeddings[0])
        index, meta_list = self._load_index_and_meta(matter_id)
        if index is None:
            index = faiss.IndexFlatIP(dim)  # inner product == cosine for unit vecs

        vecs = np.array(embeddings, dtype=np.float32)
        faiss.normalize_L2(vecs)
        index.add(vecs)  # type: ignore[arg-type]

        for chunk in chunks:
            meta_list.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "text": chunk["text"],
                    "source": chunk.get("source", ""),
                    "page": chunk.get("page"),
                    "doc_type": chunk.get("doc_type", ""),
                    "clause_type": chunk.get("clause_type"),
                    "playbook_version": chunk.get("playbook_version"),
                    "metadata": chunk.get("metadata", {}),
                }
            )

        faiss.write_index(index, str(self._index_path(matter_id)))
        with open(self._meta_path(matter_id), "wb") as f:
            pickle.dump(meta_list, f)

        logger.info(
            f"[FAISS] Added {len(chunks)} chunks → matter '{matter_id}' "
            f"(total: {index.ntotal})."
        )

    def search(
        self,
        matter_id: str,
        query_embedding: list[float],
        top_k: int,
    ) -> list[SearchResult]:
        import faiss  # type: ignore

        index, meta_list = self._load_index_and_meta(matter_id)
        if index is None or index.ntotal == 0:
            logger.warning(f"[FAISS] No index found for matter '{matter_id}'.")
            return []

        q = np.array([query_embedding], dtype=np.float32)
        faiss.normalize_L2(q)
        k = min(top_k, index.ntotal)
        scores, indices = index.search(q, k)  # type: ignore[arg-type]

        results: list[SearchResult] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            m = meta_list[idx]
            results.append(
                SearchResult(
                    chunk_id=m["chunk_id"],
                    text=m["text"],
                    source=m["source"],
                    page=m["page"],
                    score=float(score),
                    clause_type=m.get("clause_type"),
                    playbook_version=m.get("playbook_version"),
                    metadata=m.get("metadata", {}),
                )
            )
        return results

    def collection_exists(self, matter_id: str) -> bool:
        return self._index_path(matter_id).exists()

    def delete_collection(self, matter_id: str) -> None:
        for p in [self._index_path(matter_id), self._meta_path(matter_id)]:
            if p.exists():
                p.unlink()
        logger.info(f"[FAISS] Deleted index for matter '{matter_id}'.")

    def get_chunk_count(self, matter_id: str) -> int:
        import faiss  # type: ignore
        index, _ = self._load_index_and_meta(matter_id)
        return index.ntotal if index else 0


# ══════════════════════════════════════════════════════════════════════════════
# Factory — single public instance
# ══════════════════════════════════════════════════════════════════════════════

def _create_backend() -> _ChromaBackend | _FaissBackend:
    if VECTOR_STORE_BACKEND == "faiss":
        return _FaissBackend()
    return _ChromaBackend()


# Module-level singleton — imported by vector_store.py consumers
_backend: _ChromaBackend | _FaissBackend | None = None


def _get_backend() -> _ChromaBackend | _FaissBackend:
    global _backend
    if _backend is None:
        _backend = _create_backend()
    return _backend


# ── Public API ────────────────────────────────────────────────────────────────

def add_chunks(
    matter_id: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> None:
    """
    Index chunks with their pre-computed embeddings under a matter namespace.

    Args:
        matter_id:  Isolates this data from all other matters.
        chunks:     List of Chunk dicts from chunker.py.
        embeddings: Corresponding list of embedding vectors.
    """
    if not matter_id or not matter_id.strip():
        raise ValueError("matter_id must be a non-empty string for matter isolation.")
    if len(chunks) != len(embeddings):
        raise ValueError(
            f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must have the same length."
        )
    _get_backend().add_chunks(matter_id, chunks, embeddings)


def search(
    matter_id: str,
    query_embedding: list[float],
    top_k: int = 3,
) -> list[SearchResult]:
    """
    Retrieve the top-k most similar chunks from a matter's index.

    Args:
        matter_id:       Matter namespace to search within.
        query_embedding: Embedding of the query text.
        top_k:           Number of results to return (default 3, per BRD).

    Returns:
        List of SearchResult objects ordered by descending similarity score.
    """
    if not matter_id or not matter_id.strip():
        raise ValueError("matter_id must be a non-empty string for matter isolation.")
    return _get_backend().search(matter_id, query_embedding, top_k)


def collection_exists(matter_id: str) -> bool:
    """Return True if any chunks have been indexed for this matter."""
    return _get_backend().collection_exists(matter_id)


def delete_collection(matter_id: str) -> None:
    """Delete all indexed chunks for a matter (useful in tests)."""
    _get_backend().delete_collection(matter_id)


def get_chunk_count(matter_id: str) -> int:
    """Return number of chunks currently indexed for a matter."""
    return _get_backend().get_chunk_count(matter_id)

