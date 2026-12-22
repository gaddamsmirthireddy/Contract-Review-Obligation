"""
rag/retriever.py
────────────────
Top-3 evidence retriever for the RAG pipeline.

Workflow per query:
  1. Embed the query text.
  2. Search the matter-scoped vector store.
  3. Build a structured EvidencePackage (top-3 results with citation refs).
  4. If all scores fall below RAG_EVIDENCE_THRESHOLD → flag NOT_EVIDENCED.
  5. If some scores are low but not all → flag INSUFFICIENT_EVIDENCE.

Citation format:  [Source: <filename>, Page: <n>, Score: <0.xx>]

Public API:
  retrieve(matter_id, query_text, top_k) -> RetrievalResult
  build_grounded_prompt(clause_text, retrieval_result) -> str
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger

from .embedder import embed_text
from .vector_store import SearchResult, search

# ── Configuration ─────────────────────────────────────────────────────────────
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "3"))
# Minimum cosine similarity to count a chunk as "evidenced"
EVIDENCE_THRESHOLD = float(os.getenv("RAG_EVIDENCE_THRESHOLD", "0.35"))


# ── Evidence status constants ─────────────────────────────────────────────────
class EvidenceStatus:
    EVIDENCED = "EVIDENCED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_EVIDENCED = "NOT_EVIDENCED"


# ── Data classes ──────────────────────────────────────────────────────────────

@dataclass
class EvidenceChunk:
    """A single retrieved evidence chunk with citation metadata."""
    chunk_id: str
    text: str
    source: str
    page: int | None
    score: float
    clause_type: str | None
    playbook_version: str | None
    citation_ref: str  # human-readable citation string
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "source": self.source,
            "page": self.page,
            "score": round(self.score, 4),
            "clause_type": self.clause_type,
            "playbook_version": self.playbook_version,
            "citation_ref": self.citation_ref,
            "metadata": self.metadata,
        }


@dataclass
class RetrievalResult:
    """Full output of a single RAG retrieval call."""
    query: str
    matter_id: str
    top_k: int
    evidence_status: str            # EvidenceStatus constant
    chunks: list[EvidenceChunk]     # top-k results (may be empty)
    best_score: float               # highest similarity score found
    threshold: float                # configured threshold

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "matter_id": self.matter_id,
            "top_k": self.top_k,
            "evidence_status": self.evidence_status,
            "best_score": round(self.best_score, 4),
            "threshold": self.threshold,
            "chunks": [c.to_dict() for c in self.chunks],
        }

    @property
    def is_evidenced(self) -> bool:
        return self.evidence_status == EvidenceStatus.EVIDENCED

    @property
    def context_text(self) -> str:
        """Concatenate all evidence chunk texts for use in LLM prompts."""
        return "\n\n---\n\n".join(
            f"{c.citation_ref}\n{c.text}" for c in self.chunks
        )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_citation(result: SearchResult, rank: int) -> str:
    filename = Path(result.source).name if result.source else "unknown"
    page_str = f"p.{result.page}" if result.page is not None else "p.?"
    version_str = (
        f", v{result.playbook_version}" if result.playbook_version else ""
    )
    return (
        f"[{rank}] Source: {filename}{version_str}, "
        f"{page_str}, Score: {result.score:.3f}"
    )


def _determine_status(results: list[SearchResult], threshold: float) -> str:
    if not results:
        return EvidenceStatus.NOT_EVIDENCED
    above = [r for r in results if r.score >= threshold]
    if not above:
        return EvidenceStatus.NOT_EVIDENCED
    if len(above) < len(results):
        return EvidenceStatus.INSUFFICIENT_EVIDENCE
    return EvidenceStatus.EVIDENCED


# ── Public API ────────────────────────────────────────────────────────────────

def retrieve(
    matter_id: str,
    query_text: str,
    top_k: int = RAG_TOP_K,
    threshold: float = EVIDENCE_THRESHOLD,
) -> RetrievalResult:
    """
    Retrieve the top-k most relevant evidence chunks for a query within a matter.

    Args:
        matter_id:  Namespace for matter isolation.
        query_text: The clause text or question to search evidence for.
        top_k:      Number of chunks to retrieve (default: 3 per BRD).
        threshold:  Minimum score for a chunk to count as evidenced.

    Returns:
        RetrievalResult with chunks, evidence status, and citation refs.
    """
    logger.debug(
        f"Retrieving top-{top_k} evidence for matter '{matter_id}' | "
        f"query length: {len(query_text)} chars."
    )

    # 1. Embed the query
    query_embedding = embed_text(query_text)

    # 2. Vector store search
    raw_results: list[SearchResult] = search(
        matter_id=matter_id,
        query_embedding=query_embedding,
        top_k=top_k,
    )

    # 3. Determine evidence status
    status = _determine_status(raw_results, threshold)
    best_score = max((r.score for r in raw_results), default=0.0)

    if status != EvidenceStatus.EVIDENCED:
        logger.warning(
            f"Evidence status: {status} for matter '{matter_id}'. "
            f"Best score: {best_score:.3f} (threshold: {threshold})."
        )

    # 4. Build EvidenceChunk list
    evidence_chunks: list[EvidenceChunk] = []
    for rank, result in enumerate(raw_results, start=1):
        evidence_chunks.append(
            EvidenceChunk(
                chunk_id=result.chunk_id,
                text=result.text,
                source=result.source,
                page=result.page,
                score=result.score,
                clause_type=result.clause_type,
                playbook_version=result.playbook_version,
                citation_ref=_build_citation(result, rank),
                metadata=result.metadata,
            )
        )

    logger.info(
        f"Retrieval complete: {len(evidence_chunks)} chunks, "
        f"status={status}, best_score={best_score:.3f}."
    )
    return RetrievalResult(
        query=query_text,
        matter_id=matter_id,
        top_k=top_k,
        evidence_status=status,
        chunks=evidence_chunks,
        best_score=best_score,
        threshold=threshold,
    )


def build_grounded_prompt(
    clause_text: str,
    retrieval_result: RetrievalResult,
    task: str = "deviation analysis",
) -> str:
    """
    Build a fully grounded LLM prompt containing the clause and retrieved evidence.

    If evidence is NOT_EVIDENCED, the prompt explicitly instructs the model
    not to invent facts and to flag the finding accordingly (BRD §7 Rule 2).

    Args:
        clause_text:       The contract clause under analysis.
        retrieval_result:  Output of retrieve().
        task:              Short description of what the LLM should do.

    Returns:
        A ready-to-send system+user prompt string.
    """
    if retrieval_result.evidence_status == EvidenceStatus.NOT_EVIDENCED:
        evidence_block = (
            "⚠️  NO APPROVED PLAYBOOK EVIDENCE WAS FOUND for this clause.\n"
            "You MUST NOT invent or assume any playbook standard.\n"
            "Report this clause as: NOT EVIDENCED — flag for manual legal review."
        )
    elif retrieval_result.evidence_status == EvidenceStatus.INSUFFICIENT_EVIDENCE:
        evidence_block = (
            "⚠️  INSUFFICIENT EVIDENCE — only partial playbook matches were found.\n"
            "Use only the evidence provided below. Do not supplement with assumptions.\n\n"
            + retrieval_result.context_text
        )
    else:
        evidence_block = retrieval_result.context_text

    prompt = f"""You are a legal contract review assistant. Your task: {task}.

INSTRUCTIONS:
- Base every finding ONLY on the evidence provided below.
- Include the citation reference [n] for every claim you make.
- If the clause deviates from the playbook, state the deviation clearly.
- If information is missing or uncertain, label it UNCERTAIN — never invent it.
- Do not add information not present in the clause text or the evidence.

CONTRACT CLAUSE:
\"\"\"
{clause_text}
\"\"\"

APPROVED PLAYBOOK EVIDENCE:
{evidence_block}

Provide your structured analysis now.
"""
    return prompt

