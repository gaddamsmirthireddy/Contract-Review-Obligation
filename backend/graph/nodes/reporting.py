"""
graph/nodes/reporting.py
────────────────────────
Node 8: Reporting Node

Responsibilities (BRD §5.2 & §13):
  • Generate the final evidence-linked summary ONLY after Counsel Review approval.
  • Enforce defense-in-depth: refuse to generate report if counsel_decision != "APPROVED".
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from loguru import logger

from backend.graph.state import ContractReviewState


def reporting_node(state: ContractReviewState) -> dict[str, Any]:
    """Generate final evidence-linked report after Counsel Review approval."""
    history = list(state.get("node_history") or [])
    history.append("Reporting Node")

    if state.get("counsel_decision") != "APPROVED":
        msg = "Reporting blocked: Counsel Review approval is required before publishing conclusions."
        logger.error(f"[Reporting] {msg}")
        return {
            "final_report": None,
            "workflow_status": "REJECTED",
            "error_message": msg,
            "node_history": history,
        }

    deviations = state.get("deviations") or []
    obligations = state.get("obligations") or []
    clauses = state.get("clauses") or []

    uncertain_obligations = [o for o in obligations if o.get("uncertain")]
    not_evidenced = [d for d in deviations if d.get("status") == "NOT_EVIDENCED"]
    actual_deviations = [d for d in deviations if d.get("status") == "DEVIATION"]

    report = {
        "matter_id": state.get("matter_id"),
        "contract_id": state.get("contract_id"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_clauses": len(clauses),
            "total_deviations": len(actual_deviations),
            "not_evidenced_clauses": len(not_evidenced),
            "total_obligations": len(obligations),
            "uncertain_obligations": len(uncertain_obligations),
            "validation_status": state.get("validation_status"),
        },
        "counsel_approval": {
            "decision": state.get("counsel_decision"),
            "rationale": state.get("counsel_rationale"),
            "reviewer_id": state.get("counsel_reviewer_id"),
            "reviewed_at": state.get("reviewed_at"),
        },
        "knowledge_references": state.get("knowledge_references") or [],
        "clauses": clauses,
        "deviations": deviations,
        "obligations": obligations,
        "node_history": history,
    }

    logger.info(
        f"[Reporting] Generated final report for contract '{state.get('contract_id')}'."
    )
    return {
        "final_report": report,
        "workflow_status": "COMPLETED",
        "node_history": history,
    }

