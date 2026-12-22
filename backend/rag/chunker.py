"""
rag/chunker.py
──────────────
Character-level sliding-window chunker for the RAG pipeline.

BRD §8 (Implementation Boundaries):
  • Chunk size  : 500–800 characters
  • Overlap     : 50–100 characters
  • Default     : 700 chars / 75 overlap  (from .env RAG_CHUNK_SIZE / RAG_CHUNK_OVERLAP)

Each output chunk carries full provenance metadata so the retriever can
build accurate citations.

Chunk schema:
  {
      "chunk_id":        str,      # "{source_stem}_p{page}_c{idx}"
      "text":            str,      # the chunk text
      "source":          str,      # original file path
      "page":            int|None,
      "doc_type":        str,
      "char_start":      int,      # character offset in the original page text
      "char_end":        int,
      "clause_type":     str|None, # forwarded from metadata if present
      "playbook_version":str|None, # forwarded from metadata if present
      "metadata":        dict      # any other metadata from the RawDocument
  }
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from loguru import logger

# ── Defaults (overridden by env vars) ─────────────────────────────────────────
DEFAULT_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "700"))
DEFAULT_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "75"))

# Bounds enforced by BRD
MIN_CHUNK_SIZE = 500
MAX_CHUNK_SIZE = 800
MIN_OVERLAP = 50
MAX_OVERLAP = 100

# ── Type alias ────────────────────────────────────────────────────────────────
RawDocument = dict[str, Any]
Chunk = dict[str, Any]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


def _build_chunk_id(source: str, page: int | None, chunk_idx: int) -> str:
    stem = Path(source).stem
    page_str = f"p{page}" if page is not None else "p0"
    return f"{stem}_{page_str}_c{chunk_idx}"


def _sentence_aware_split(text: str, chunk_size: int, overlap: int) -> list[tuple[int, int]]:
    """
    Return (start, end) character ranges for chunks.

    Strategy:
      1. Walk forward by (chunk_size - overlap) steps.
      2. Try to end each chunk at the nearest sentence boundary
         ('. ', '! ', '? ', '\\n') within a ±50 char tolerance window.
      3. If no boundary found, cut hard at chunk_size.
    """
    boundary_re = re.compile(r"[.!?]\s|\n")
    ranges: list[tuple[int, int]] = []
    start = 0
    text_len = len(text)
    step = chunk_size - overlap

    while start < text_len:
        end = min(start + chunk_size, text_len)

        # Try to snap end to a sentence boundary within tolerance
        if end < text_len:
            window_start = max(start + MIN_CHUNK_SIZE, end - 50)
            window_end = min(end + 50, text_len)
            best_boundary = None
            for m in boundary_re.finditer(text, window_start, window_end):
                best_boundary = m.end()
            if best_boundary:
                end = best_boundary

        ranges.append((start, end))
        if end >= text_len:
            break
        start = end - overlap

    return ranges


# ── Public API ────────────────────────────────────────────────────────────────

def chunk_document(
    raw_doc: RawDocument,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[Chunk]:
    """
    Chunk a single RawDocument into overlapping text chunks.

    Args:
        raw_doc:    A RawDocument dict produced by loader.py.
        chunk_size: Target chunk size in characters (clamped to 500–800).
        overlap:    Overlap between successive chunks in characters (clamped to 50–100).

    Returns:
        List of Chunk dicts with full metadata.
    """
    chunk_size = _clamp(chunk_size, MIN_CHUNK_SIZE, MAX_CHUNK_SIZE)
    overlap = _clamp(overlap, MIN_OVERLAP, MAX_OVERLAP)

    text: str = raw_doc.get("text", "").strip()
    if not text:
        logger.warning(
            f"Empty text in raw document from '{raw_doc.get('source')}' "
            f"page {raw_doc.get('page')}. Skipping."
        )
        return []

    source = raw_doc.get("source", "unknown")
    page = raw_doc.get("page")
    doc_type = raw_doc.get("doc_type", "unknown")
    extra_meta = raw_doc.get("metadata", {}) or {}

    ranges = _sentence_aware_split(text, chunk_size, overlap)
    chunks: list[Chunk] = []

    for idx, (start, end) in enumerate(ranges):
        chunk_text = text[start:end].strip()
        if not chunk_text:
            continue
        chunks.append(
            {
                "chunk_id": _build_chunk_id(source, page, idx),
                "text": chunk_text,
                "source": source,
                "page": page,
                "doc_type": doc_type,
                "char_start": start,
                "char_end": end,
                "clause_type": extra_meta.get("clause_type"),
                "playbook_version": extra_meta.get("playbook_version"),
                "metadata": extra_meta,
            }
        )

    logger.debug(
        f"Chunked '{Path(source).name}' page {page}: "
        f"{len(ranges)} ranges → {len(chunks)} non-empty chunks "
        f"(size={chunk_size}, overlap={overlap})."
    )
    return chunks


def chunk_documents(
    raw_docs: list[RawDocument],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[Chunk]:
    """
    Chunk a list of RawDocuments and return a flat list of all chunks.
    """
    all_chunks: list[Chunk] = []
    for doc in raw_docs:
        all_chunks.extend(chunk_document(doc, chunk_size=chunk_size, overlap=overlap))
    logger.info(
        f"Total chunks produced: {len(all_chunks)} "
        f"from {len(raw_docs)} raw documents."
    )
    return all_chunks

