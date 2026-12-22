"""
rag/indexer.py
──────────────
Knowledge-pack indexing CLI and importable function.

Usage (CLI):
    python -m backend.rag.indexer --source knowledge_pack/playbooks --matter-id GLOBAL_PLAYBOOK
    python -m backend.rag.indexer --source data/synthetic_cases/case1.pdf --matter-id matter-001

Usage (Python):
    from backend.rag.indexer import index_source
    index_source("knowledge_pack/playbooks", matter_id="GLOBAL_PLAYBOOK")
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from loguru import logger
from tqdm import tqdm

from .chunker import chunk_documents
from .embedder import embed_texts
from .loader import load_directory, load_document
from .vector_store import add_chunks, get_chunk_count


def index_source(
    source: str | Path,
    matter_id: str,
    chunk_size: int = 700,
    overlap: int = 75,
    batch_size: int = 32,
) -> dict:
    """
    Load, chunk, embed, and index all documents from a file or directory.

    Args:
        source:     Path to a file or directory.
        matter_id:  Vector store namespace (use a stable identifier).
        chunk_size: Characters per chunk (500–800).
        overlap:    Overlap between chunks (50–100).
        batch_size: Number of chunks to embed and upsert per batch.

    Returns:
        Summary dict with file count, chunk count, and elapsed time.
    """
    start = time.perf_counter()
    source = Path(source).resolve()

    logger.info(f"=== Indexing START | matter='{matter_id}' | source='{source}' ===")

    # 1. Load documents
    if source.is_dir():
        raw_docs = load_directory(source)
    else:
        raw_docs = load_document(source)

    if not raw_docs:
        logger.warning("No documents loaded. Indexing aborted.")
        return {"files": 0, "raw_docs": 0, "chunks": 0, "elapsed_s": 0}

    # 2. Chunk
    all_chunks = chunk_documents(raw_docs, chunk_size=chunk_size, overlap=overlap)
    if not all_chunks:
        logger.warning("No chunks produced. Indexing aborted.")
        return {"files": 0, "raw_docs": len(raw_docs), "chunks": 0, "elapsed_s": 0}

    # 3. Embed + index in batches (avoids OOM for large knowledge packs)
    total_indexed = 0
    for i in tqdm(range(0, len(all_chunks), batch_size), desc="Indexing batches"):
        batch = all_chunks[i : i + batch_size]
        texts = [c["text"] for c in batch]
        embeddings = embed_texts(texts)
        add_chunks(matter_id=matter_id, chunks=batch, embeddings=embeddings)
        total_indexed += len(batch)

    elapsed = time.perf_counter() - start
    final_count = get_chunk_count(matter_id)

    summary = {
        "source": str(source),
        "matter_id": matter_id,
        "raw_docs": len(raw_docs),
        "chunks_indexed": total_indexed,
        "total_in_store": final_count,
        "elapsed_s": round(elapsed, 2),
    }
    logger.info(
        f"=== Indexing DONE | {total_indexed} chunks | "
        f"{elapsed:.1f}s | matter='{matter_id}' ==="
    )
    return summary


# ── CLI ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Index a knowledge pack or document into the RAG vector store."
    )
    parser.add_argument(
        "--source",
        required=True,
        help="Path to a PDF/CSV/JSON file or a directory of such files.",
    )
    parser.add_argument(
        "--matter-id",
        required=True,
        help="Matter namespace for vector store isolation (e.g. 'GLOBAL_PLAYBOOK' or 'matter-001').",
    )
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--overlap", type=int, default=75)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    result = index_source(
        source=args.source,
        matter_id=args.matter_id,
        chunk_size=args.chunk_size,
        overlap=args.overlap,
        batch_size=args.batch_size,
    )
    print("\n── Indexing Summary ──────────────────────────────")
    for k, v in result.items():
        print(f"  {k:<22}: {v}")

