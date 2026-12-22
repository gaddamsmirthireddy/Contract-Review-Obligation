"""
graph/nodes/validation.py
─────────────────────────
Node 6: Validation Node

Responsibilities (BRD §5.2, §7, §13):
  • Deterministic safety, policy, and schema checks (NO LLM calls).
  • Verify every deviation includes contract_citation and playbook_citation
    (unless status == NOT_EVIDENCED).
  • Schema-validate obligation dates (YYYY-MM-DD or UNCERTAIN), parties, and amounts.
  • Verify no secrets / API key patterns appear in outputs.
  • Set validation_status = "PASS" or "FAIL" with detailed validation_errors.
"""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

from backend.graph.state import ContractReviewState

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_AMOUNT_RE = re.compile(
    r"^(?:USD|EUR|GBP|\$|€|£)?\s?\d[\d,]*(?:\.\d{1,2})?(?:\s*%?(?:\s+[A-Za-z%]+){0,3})?$"
)
_SECRET_RE = re.compile(r"(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,})")


def validation_node(state: ContractReviewState) -> dict[str, Any]:
    """Apply deterministic schema, safety, and policy checks to all outputs."""
    history = list(state.get("node_history") or [])
    history.append("Validation Node")

    errors: list[str] = []
    clauses = state.get("clauses") or []
    deviations = state.get("deviations") or []
    obligations = state.get("obligations") or []

    if not clauses:
        errors.append("No clauses present in state.")

    # 1. Citation & grounding checks on deviations
    for dev in deviations:
        cid = dev.get("clause_id", "?")
        status = dev.get("status", "")
        if not dev.get("contract_citation"):
            errors.append(f"Deviation for '{cid}' missing contract_citation.")
        if status != "NOT_EVIDENCED" and not dev.get("playbook_citation"):
            errors.append(f"Deviation for '{cid}' missing playbook_citation.")

    # 2. Schema checks on obligations (dates, parties, amounts)
    for obl in obligations:
        oid = obl.get("obligation_id", "?")
        due = str(obl.get("due_date") or "").strip()
        if due and due.upper() != "UNCERTAIN" and not _DATE_RE.match(due):
            errors.append(
                f"Obligation '{oid}' has invalid due_date '{due}' (expected YYYY-MM-DD or UNCERTAIN)."
            )
        party = str(obl.get("party") or "").strip()
        if not party:
            errors.append(f"Obligation '{oid}' missing party (use UNCERTAIN if unknown).")
        amount = str(obl.get("amount") or "").strip()
        if amount and amount.upper() not in {"N/A", "UNCERTAIN"} and not _AMOUNT_RE.match(amount):
            errors.append(
                f"Obligation '{oid}' has invalid amount '{amount}' (expected currency/number, N/A, or UNCERTAIN)."
            )

    # 3. Secret-leakage check across serialized outputs
    serialized = f"{clauses} {deviations} {obligations}"
    if _SECRET_RE.search(serialized):
        errors.append("Potential API key or secret detected in graph output.")

    if errors:
        logger.warning(f"[Validation] FAIL ({len(errors)} errors): {errors}")
        return {
            "validation_status": "FAIL",
            "validation_errors": errors,
            "workflow_status": "MANUAL_REVIEW",
            "route_to_manual_review": True,
            "node_history": history,
        }

    logger.info("[Validation] PASS — all schema, citation, and safety checks succeeded.")
    return {
        "validation_status": "PASS",
        "validation_errors": [],
        "workflow_status": "AWAITING_REVIEW",
        "route_to_manual_review": False,
        "node_history": history,
    }

