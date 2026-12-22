"""
graph/nodes/secure_intake.py
────────────────────────────
Node 1: Secure Intake Node

Responsibilities (BRD §5.2 & §7):
  • Validate file type / size (via rag.loader) when source_file is provided.
  • Load text from PDF, CSV, or JSON, or accept pre-supplied raw_text.
  • Sanitize untrusted document text against prompt-injection attempts.
  • Initialize shared state defaults (node_history, workflow_status, etc.).
  • On invalid/unsupported input → route to controlled manual-review path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from loguru import logger

from backend.core.security import detect_pii, sanitize_untrusted_text
from backend.graph.state import ContractReviewState
from backend.rag.loader import load_document


def secure_intake_node(state: ContractReviewState) -> dict[str, Any]:
    """Validate and ingest contract input, initializing shared graph state."""
    history = list(state.get("node_history") or [])
    history.append("Secure Intake Node")

    matter_id = (state.get("matter_id") or "").strip()
    contract_id = (state.get("contract_id") or "").strip()
    source_file = (state.get("source_file") or "").strip()
    raw_text = (state.get("raw_text") or "").strip()
    playbook_matter_id = (state.get("playbook_matter_id") or "GLOBAL_PLAYBOOK").strip()

    if not matter_id or not contract_id:
        msg = "Missing required matter_id or contract_id."
        logger.error(f"[Secure Intake] {msg}")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }

    # Load from source_file if raw_text was not directly provided
    pre_structured_clauses: list[dict[str, Any]] = []
    if source_file and not raw_text:
        try:
            docs = load_document(source_file)
            if not docs:
                raise ValueError(f"No extractable text found in '{Path(source_file).name}'.")
            raw_text = "\n\n".join(d["text"] for d in docs if d.get("text"))
            # Preserve structured clause metadata if source is JSON/CSV with clause_type
            for idx, d in enumerate(docs, start=1):
                meta = d.get("metadata") or {}
                if meta.get("clause_type"):
                    pre_structured_clauses.append(
                        {
                            "clause_id": meta.get("clause_id") or f"CL-{idx:03d}",
                            "clause_type": str(meta["clause_type"]),
                            "source_text": d["text"],
                            "page": d.get("page", idx),
                        }
                    )
        except Exception as exc:
            msg = f"Intake failed for '{source_file}': {exc}"
            logger.warning(f"[Secure Intake] {msg} → routing to manual review.")
            return {
                "node_history": history,
                "workflow_status": "MANUAL_REVIEW",
                "validation_status": "ERROR",
                "validation_errors": [msg],
                "route_to_manual_review": True,
                "error_message": msg,
            }

    if not raw_text:
        msg = "No contract text or valid source_file provided."
        logger.warning(f"[Secure Intake] {msg}")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }

    cleaned_text, injection_flagged = sanitize_untrusted_text(raw_text)
    if injection_flagged:
        logger.warning(
            f"[Secure Intake] Potential prompt injection directive sanitized in contract '{contract_id}'."
        )

    pii_hits = detect_pii(cleaned_text)
    if pii_hits:
        logger.warning(
            f"[Secure Intake] Potential non-synthetic PII detected ({', '.join(pii_hits)}) in contract '{contract_id}'."
        )

    logger.info(
        f"[Secure Intake] Accepted contract '{contract_id}' for matter '{matter_id}' "
        f"({len(cleaned_text)} chars)."
    )
    return {
        "matter_id": matter_id,
        "contract_id": contract_id,
        "playbook_matter_id": playbook_matter_id,
        "raw_text": cleaned_text,
        "clauses": pre_structured_clauses,
        "knowledge_references": [],
        "retrieved_chunks": [],
        "vector_index_metadata": {},
        "deviations": [],
        "obligations": [],
        "validation_status": "PENDING",
        "validation_errors": [],
        "workflow_status": "IN_PROGRESS",
        "node_history": history,
        "route_to_manual_review": False,
        "counsel_decision": None,
        "counsel_rationale": None,
        "counsel_reviewer_id": None,
        "reviewed_at": None,
        "final_report": None,
        "error_message": None,
    }

