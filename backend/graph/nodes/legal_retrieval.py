"""
graph/nodes/legal_retrieval.py
──────────────────────────────
Node 3: Legal Retrieval Node

Responsibilities (BRD §5.2 & §15):
  • Retrieve top-3 approved playbook evidence chunks per segmented clause.
  • Enforce matter/playbook isolation (query only the approved playbook namespace).
  • Attach source metadata, similarity scores, citation_ref, and evidence_status.
  • On retrieval failure → route to controlled manual-review path.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from backend.graph.state import ContractReviewState
from backend.rag.retriever import retrieve


def legal_retrieval_node(state: ContractReviewState) -> dict[str, Any]:
    """Retrieve top-3 approved playbook evidence chunks for every clause."""
    history = list(state.get("node_history") or [])
    history.append("Legal Retrieval Node")

    clauses = state.get("clauses") or []
    playbook_ns = state.get("playbook_matter_id") or "GLOBAL_PLAYBOOK"

    if not clauses:
        msg = "No clauses available for legal retrieval."
        logger.warning(f"[Legal Retrieval] {msg}")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "route_to_manual_review": True,
            "error_message": msg,
        }

    try:
        retrieved_records: list[dict[str, Any]] = []
        knowledge_refs: set[str] = set()

        for clause in clauses:
            result = retrieve(
                matter_id=playbook_ns,
                query_text=clause["source_text"],
                top_k=3,
            )
            chunk_dicts = [c.to_dict() for c in result.chunks]
            for c in chunk_dicts:
                if c.get("source"):
                    knowledge_refs.add(c["source"])

            retrieved_records.append(
                {
                    "clause_id": clause["clause_id"],
                    "clause_type": clause["clause_type"],
                    "evidence_status": result.evidence_status,
                    "best_score": round(result.best_score, 4),
                    "chunks": chunk_dicts,
                }
            )

        logger.info(
            f"[Legal Retrieval] Retrieved top-3 evidence for {len(retrieved_records)} clauses "
            f"from namespace '{playbook_ns}'."
        )
        return {
            "retrieved_chunks": retrieved_records,
            "knowledge_references": sorted(knowledge_refs),
            "vector_index_metadata": {
                "namespace": playbook_ns,
                "top_k": 3,
                "clauses_queried": len(retrieved_records),
            },
            "node_history": history,
            "route_to_manual_review": False,
        }
    except Exception as exc:
        msg = f"Legal retrieval failed: {exc}"
        logger.error(f"[Legal Retrieval] {msg} → routing to manual review.")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }

