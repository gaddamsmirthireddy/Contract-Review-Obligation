"""
graph/nodes/manual_review.py
────────────────────────────
Controlled Exception / Manual Review Path Node

Reached whenever:
  • Secure Intake rejects an unsupported/corrupt/empty file
  • Retrieval or LLM model invocation fails
  • Validation Node returns FAIL
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from backend.graph.state import ContractReviewState


def manual_review_node(state: ContractReviewState) -> dict[str, Any]:
    """Terminate automated processing cleanly and flag for manual legal review."""
    history = list(state.get("node_history") or [])
    history.append("Manual Review Path")

    reason = state.get("error_message") or "; ".join(state.get("validation_errors") or []) or "Manual review required."
    logger.warning(
        f"[Manual Review] Contract '{state.get('contract_id')}' routed to manual review: {reason}"
    )
    return {
        "workflow_status": "MANUAL_REVIEW",
        "final_report": None,
        "error_message": reason,
        "node_history": history,
    }

