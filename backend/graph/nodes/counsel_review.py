"""
graph/nodes/counsel_review.py
─────────────────────────────
Node 7: Counsel Review Node (Human-in-the-Loop Interrupt)

Responsibilities (BRD §5.2, §7, §13):
  • Pause workflow execution via LangGraph `interrupt(...)` until an authorized
    legal counsel submits a decision ("APPROVED" | "REJECTED") and rationale.
  • Never allow legal conclusions to be published without explicit approval.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from langgraph.types import interrupt  # type: ignore
from loguru import logger

from backend.graph.state import ContractReviewState


def counsel_review_node(state: ContractReviewState) -> dict[str, Any]:
    """Pause for human counsel review and record the decision."""
    history = list(state.get("node_history") or [])
    history.append("Counsel Review Node")

    review_payload = {
        "matter_id": state.get("matter_id"),
        "contract_id": state.get("contract_id"),
        "validation_status": state.get("validation_status"),
        "clauses_count": len(state.get("clauses") or []),
        "deviations": state.get("deviations") or [],
        "obligations": state.get("obligations") or [],
        "knowledge_references": state.get("knowledge_references") or [],
    }

    logger.info(
        f"[Counsel Review] Pausing workflow for human decision on contract "
        f"'{state.get('contract_id')}'."
    )

    # LangGraph human-in-the-loop interrupt: pauses here until resumed with Command(resume=...)
    human_response = interrupt(review_payload)

    decision = "REJECTED"
    rationale = ""
    reviewer_id = "unknown"

    if isinstance(human_response, dict):
        decision = str(human_response.get("decision") or "REJECTED").upper().strip()
        rationale = str(human_response.get("rationale") or "").strip()
        reviewer_id = str(human_response.get("reviewer_id") or "counsel-1").strip()

    if decision not in {"APPROVED", "REJECTED"}:
        decision = "REJECTED"

    reviewed_at = datetime.now(timezone.utc).isoformat()
    workflow_status = "APPROVED" if decision == "APPROVED" else "REJECTED"

    logger.info(
        f"[Counsel Review] Decision recorded: {decision} by '{reviewer_id}'."
    )
    return {
        "counsel_decision": decision,
        "counsel_rationale": rationale,
        "counsel_reviewer_id": reviewer_id,
        "reviewed_at": reviewed_at,
        "workflow_status": workflow_status,
        "node_history": history,
    }

