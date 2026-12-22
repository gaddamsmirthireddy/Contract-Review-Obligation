"""
graph/nodes/clause_segmentation.py
──────────────────────────────────
Node 2: Clause Segmentation Node

Responsibilities:
  • Identify contract clauses with their clause_type and exact source_text.
  • Priority 1: Preserve pre-structured clauses (from CSV/JSON test cases).
  • Priority 2: Local regex/heading segmentation for text/PDF contracts (0 LLM calls).
  • Priority 3: Fallback to LLM segmentation if no standard headings are found.
  • On LLM/model failure → route to controlled manual-review path.
"""

from __future__ import annotations

import re
from typing import Any

from loguru import logger

from backend.graph.llm import LLMInvocationError, invoke_llm_json
from backend.graph.state import ContractReviewState

_SEGMENTATION_SYSTEM_PROMPT = (
    "You are a legal contract segmentation assistant. "
    "Extract distinct clauses from the provided contract text. "
    "Return ONLY a JSON array of objects, each with keys: "
    '"clause_id" (e.g. "CL-001"), "clause_type" (snake_case, e.g. "confidentiality", '
    '"payment_terms", "limitation_of_liability", "termination", "governing_law", '
    '"intellectual_property", "renewal", "indemnification"), '
    '"source_text" (exact verbatim text from the contract), and "page" (int, default 1). '
    "Never invent text not present in the contract."
)

_HEADING_RE = re.compile(
    r"(?m)^(?:\s*(?:\d+\.|Section\s+\d+[\.:]?)\s*)?"
    r"(CONFIDENTIALITY|PAYMENT\s+TERMS|LIMITATION\s+OF\s+LIABILITY|TERMINATION(?:\s+FOR\s+CAUSE)?|"
    r"GOVERNING\s+LAW(?:\s+AND\s+DISPUTE\s+RESOLUTION)?|INTELLECTUAL\s+PROPERTY|"
    r"RENEWAL(?:\s+AND\s+NOTICE)?|INDEMNIFICATION|FORCE\s+MAJEURE|WARRANTIES?)"
    r"(?:\s+CLAUSE)?\s*[:\-–]?\s*"
)


def _normalize_clause_type(heading: str) -> str:
    h = heading.lower().strip()
    if "confidential" in h:
        return "confidentiality"
    if "payment" in h:
        return "payment_terms"
    if "liability" in h:
        return "limitation_of_liability"
    if "terminat" in h:
        return "termination"
    if "governing" in h:
        return "governing_law"
    if "intellectual" in h:
        return "intellectual_property"
    if "renewal" in h:
        return "renewal"
    if "indemnif" in h:
        return "indemnification"
    return re.sub(r"\s+", "_", h)


def _segment_locally(raw_text: str) -> list[dict[str, Any]]:
    """
    Split contract text into clauses using standard legal section headings (0 LLM calls).
    Returns [] if fewer than 2 headings are matched so the LLM fallback can handle
    unstructured prose.
    """
    matches = list(_HEADING_RE.finditer(raw_text))
    if len(matches) < 2:
        return []

    clauses: list[dict[str, Any]] = []
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
        body = raw_text[start:end].strip()
        if not body:
            continue
        clauses.append(
            {
                "clause_id": f"CL-{idx + 1:03d}",
                "clause_type": _normalize_clause_type(m.group(1)),
                "source_text": body,
                "page": 1,
            }
        )
    return clauses


def clause_segmentation_node(state: ContractReviewState) -> dict[str, Any]:
    """Segment contract text into typed clauses with exact source text."""
    history = list(state.get("node_history") or [])
    history.append("Clause Segmentation Node")

    existing_clauses = state.get("clauses") or []
    if existing_clauses:
        logger.info(
            f"[Clause Segmentation] Using {len(existing_clauses)} pre-structured clauses."
        )
        return {
            "clauses": existing_clauses,
            "node_history": history,
            "route_to_manual_review": False,
        }

    raw_text = state.get("raw_text") or ""

    local_clauses = _segment_locally(raw_text)
    if local_clauses:
        logger.info(
            f"[Clause Segmentation] Locally segmented {len(local_clauses)} clauses (0 LLM calls)."
        )
        return {
            "clauses": local_clauses,
            "node_history": history,
            "route_to_manual_review": False,
        }

    try:
        user_prompt = f"Segment the following contract into clauses:\n\n{raw_text}"
        parsed = invoke_llm_json(_SEGMENTATION_SYSTEM_PROMPT, user_prompt)
        if not isinstance(parsed, list) or not parsed:
            raise LLMInvocationError("Segmentation output must be a non-empty JSON list.")

        normalized: list[dict[str, Any]] = []
        for idx, item in enumerate(parsed, start=1):
            if not isinstance(item, dict) or not item.get("source_text"):
                continue
            normalized.append(
                {
                    "clause_id": str(item.get("clause_id") or f"CL-{idx:03d}"),
                    "clause_type": str(item.get("clause_type") or "general"),
                    "source_text": str(item["source_text"]).strip(),
                    "page": int(item.get("page") or 1),
                }
            )

        if not normalized:
            raise LLMInvocationError("No valid clauses extracted from segmentation output.")

        logger.info(f"[Clause Segmentation] LLM extracted {len(normalized)} clauses.")
        return {
            "clauses": normalized,
            "node_history": history,
            "route_to_manual_review": False,
        }
    except Exception as exc:
        msg = f"Clause segmentation failed: {exc}"
        logger.error(f"[Clause Segmentation] {msg} → routing to manual review.")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }
