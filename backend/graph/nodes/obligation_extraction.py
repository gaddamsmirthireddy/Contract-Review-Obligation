"""
graph/nodes/obligation_extraction.py
────────────────────────────────────
Node 5: Obligation Extraction Node

Responsibilities (BRD §5.1 & §5.2):
  • Extract party, owner, due_date, renewal_terms, notice_details, and amount.
  • Label missing or uncertain information as "UNCERTAIN" and set uncertain=True
    rather than inventing values.
  • On LLM failure → route to controlled manual-review path.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from backend.graph.llm import invoke_llm_json
from backend.graph.state import ContractReviewState

_OBLIGATION_SYSTEM_PROMPT = (
    "You are a legal obligation extraction assistant. "
    "Extract contractual obligations from the provided clauses. "
    "Return ONLY a JSON array of obligation objects, each with keys: "
    '"obligation_id" (e.g. "OBL-001"), "clause_id", "obligation_summary", '
    '"party", "owner", "due_date" (ISO YYYY-MM-DD or "UNCERTAIN"), '
    '"renewal_terms" (string or "UNCERTAIN"), "notice_details" (string or "UNCERTAIN"), '
    '"amount" (string or "N/A" or "UNCERTAIN"), and "uncertain" (boolean). '
    'CRITICAL: If any value is missing or ambiguous in the text, set it to "UNCERTAIN" '
    "and set uncertain=true. Never invent dates, parties, or amounts."
)


def obligation_extraction_node(state: ContractReviewState) -> dict[str, Any]:
    """Extract obligations from segmented clauses without inventing missing fields."""
    history = list(state.get("node_history") or [])
    history.append("Obligation Extraction Node")

    clauses = state.get("clauses") or []
    try:
        clauses_text = "\n\n".join(
            f"[{c['clause_id']} | {c['clause_type']}]\n{c['source_text']}"
            for c in clauses
        )
        user_prompt = f"Extract all obligations from these contract clauses:\n\n{clauses_text}"
        parsed = invoke_llm_json(_OBLIGATION_SYSTEM_PROMPT, user_prompt)
        if not isinstance(parsed, list):
            raise ValueError("Obligation extraction output must be a JSON array.")

        normalized: list[dict[str, Any]] = []
        for idx, item in enumerate(parsed, start=1):
            if not isinstance(item, dict):
                continue
            party = str(item.get("party") or "UNCERTAIN").strip()
            owner = str(item.get("owner") or "UNCERTAIN").strip()
            due_date = str(item.get("due_date") or "UNCERTAIN").strip()
            renewal_terms = str(item.get("renewal_terms") or "UNCERTAIN").strip()
            notice_details = str(item.get("notice_details") or "UNCERTAIN").strip()
            amount = str(item.get("amount") or "N/A").strip()

            has_uncertain = bool(item.get("uncertain", False)) or any(
                val.upper() == "UNCERTAIN"
                for val in (party, owner, due_date, renewal_terms, notice_details, amount)
            )

            normalized.append(
                {
                    "obligation_id": str(item.get("obligation_id") or f"OBL-{idx:03d}"),
                    "clause_id": str(item.get("clause_id") or "UNKNOWN"),
                    "obligation_summary": str(item.get("obligation_summary") or "").strip(),
                    "party": party,
                    "owner": owner,
                    "due_date": due_date,
                    "renewal_terms": renewal_terms,
                    "notice_details": notice_details,
                    "amount": amount,
                    "uncertain": has_uncertain,
                }
            )

        logger.info(f"[Obligation Extraction] Extracted {len(normalized)} obligations.")
        return {
            "obligations": normalized,
            "node_history": history,
            "route_to_manual_review": False,
        }
    except Exception as exc:
        msg = f"Obligation extraction failed: {exc}"
        logger.error(f"[Obligation Extraction] {msg} → routing to manual review.")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }

