"""
rag/loader.py
─────────────
Document loader for the Contract Review RAG pipeline.

Supports:
  • PDF  → PyMuPDF  (text-based PDFs only; OCR is a stretch feature)
  • CSV  → pandas
  • JSON → pandas / stdlib json

Returns a list of RawDocument dicts ready for the chunker:
  {
      "text":     str,          # full extracted text of one page / row
      "source":   str,          # file path
      "page":     int | None,   # page number for PDFs, row index for tabular
      "doc_type": str,          # "pdf" | "csv" | "json"
      "metadata": dict          # any extra k/v from the file
  }
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pandas as pd

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None  # type: ignore

from loguru import logger


# ── Types ─────────────────────────────────────────────────────────────────────

RawDocument = dict[str, Any]

# File types the system accepts (security allowlist)
ALLOWED_EXTENSIONS = {".pdf", ".csv", ".json", ".docx"}
MAX_FILE_SIZE_MB = 20
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024


# ── Validation ────────────────────────────────────────────────────────────────

def _validate_file(path: Path) -> None:
    """Raise ValueError for unsupported or oversized files."""
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{path.suffix}'. "
            f"Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )
    size = path.stat().st_size
    if size > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File '{path.name}' is {size / 1_048_576:.1f} MB, "
            f"exceeds limit of {MAX_FILE_SIZE_MB} MB."
        )


# ── PDF Loader ────────────────────────────────────────────────────────────────

def _load_pdf(path: Path) -> list[RawDocument]:
    """Extract text page-by-page from a text-based PDF using PyMuPDF."""
    if fitz is None:
        raise ImportError(
            "PyMuPDF is not installed. Run: pip install pymupdf"
        )
    docs: list[RawDocument] = []
    with fitz.open(str(path)) as pdf:
        for page_num, page in enumerate(pdf, start=1):
            text = page.get_text("text").strip()
            if not text:
                logger.warning(
                    f"Page {page_num} of '{path.name}' has no extractable text "
                    f"(possibly scanned). Skipping."
                )
                continue
            docs.append(
                {
                    "text": text,
                    "source": str(path),
                    "page": page_num,
                    "doc_type": "pdf",
                    "metadata": {"total_pages": len(pdf)},
                }
            )
    logger.info(f"PDF '{path.name}': extracted {len(docs)} pages with text.")
    return docs


# ── CSV Loader ────────────────────────────────────────────────────────────────

def _load_csv(path: Path) -> list[RawDocument]:
    """
    Load a CSV where each row becomes one RawDocument.
    If a 'text' column exists it is used directly; otherwise all columns
    are joined as 'key: value' pairs.
    """
    df = pd.read_csv(path, dtype=str).fillna("")
    docs: list[RawDocument] = []
    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        if "text" in row_dict:
            text = row_dict.pop("text")
        else:
            text = " | ".join(f"{k}: {v}" for k, v in row_dict.items() if v)
        docs.append(
            {
                "text": text.strip(),
                "source": str(path),
                "page": int(idx),  # type: ignore[arg-type]
                "doc_type": "csv",
                "metadata": row_dict,
            }
        )
    logger.info(f"CSV '{path.name}': loaded {len(docs)} rows.")
    return docs


# ── JSON Loader ───────────────────────────────────────────────────────────────

def _load_json(path: Path) -> list[RawDocument]:
    """
    Load a JSON file.
    Supports:
      • A list of objects → one RawDocument per object.
      • A single object   → one RawDocument for the whole file.
    Each object should have a 'text' key; otherwise its full JSON repr is used.
    """
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    if isinstance(data, dict):
        data = [data]

    docs: list[RawDocument] = []
    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            item = {"value": str(item)}
        text = item.pop("text", None) or json.dumps(item, ensure_ascii=False)
        docs.append(
            {
                "text": text.strip(),
                "source": str(path),
                "page": idx,
                "doc_type": "json",
                "metadata": item,
            }
        )
    logger.info(f"JSON '{path.name}': loaded {len(docs)} entries.")
    return docs


def _load_docx(path: Path) -> list[RawDocument]:
    """Extract paragraph text from a Word (.docx) contract using python-docx."""
    try:
        import docx  # type: ignore
    except ImportError as exc:
        raise ImportError("python-docx is not installed. Run: pip install python-docx") from exc

    document = docx.Document(str(path))
    paragraphs = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
    full_text = "\n\n".join(paragraphs)
    if not full_text:
        return []
    logger.info(f"DOCX '{path.name}': extracted {len(paragraphs)} paragraphs.")
    return [
        {
            "text": full_text,
            "source": str(path),
            "page": 1,
            "doc_type": "docx",
            "metadata": {"paragraphs": len(paragraphs)},
        }
    ]


# ── Public API ────────────────────────────────────────────────────────────────

def load_document(file_path: str | Path) -> list[RawDocument]:
    """
    Load a single document and return its RawDocument list.

    Args:
        file_path: Absolute or relative path to a PDF, CSV, JSON, or DOCX file.

    Returns:
        List of RawDocument dicts (one per page / row / entry).

    Raises:
        ValueError: for unsupported file type or oversized file.
        FileNotFoundError: if the path does not exist.
    """
    path = Path(file_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    _validate_file(path)

    ext = path.suffix.lower()
    if ext == ".pdf":
        return _load_pdf(path)
    elif ext == ".csv":
        return _load_csv(path)
    elif ext == ".json":
        return _load_json(path)
    elif ext == ".docx":
        return _load_docx(path)
    else:
        raise ValueError(f"Unhandled extension: {ext}")


def load_directory(dir_path: str | Path) -> list[RawDocument]:
    """
    Recursively load all supported documents from a directory.

    Args:
        dir_path: Path to a directory.

    Returns:
        Concatenated list of RawDocument dicts from every valid file found.
    """
    dir_path = Path(dir_path).resolve()
    if not dir_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {dir_path}")

    all_docs: list[RawDocument] = []
    for file_path in sorted(dir_path.rglob("*")):
        if file_path.is_file() and file_path.suffix.lower() in ALLOWED_EXTENSIONS:
            try:
                docs = load_document(file_path)
                all_docs.extend(docs)
            except Exception as exc:
                logger.error(f"Skipping '{file_path.name}': {exc}")

    logger.info(
        f"Directory '{dir_path.name}': loaded {len(all_docs)} total raw documents."
    )
    return all_docs


# ── CLI entry-point (called by indexing script) ───────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Load and preview documents from a file or directory."
    )
    parser.add_argument("--source", required=True, help="File or directory path.")
    args = parser.parse_args()

    src = Path(args.source)
    if src.is_dir():
        documents = load_directory(src)
    else:
        documents = load_document(src)

    print(f"\nLoaded {len(documents)} raw document segments.")
    for i, doc in enumerate(documents[:3]):
        print(f"\n--- Sample {i + 1} (source={doc['source']}, page={doc['page']}) ---")
        print(doc["text"][:300])

