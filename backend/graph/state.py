"""
graph/state.py
──────────────
Shared typed state for the predefined 8-node LangGraph workflow.

Matches architecture.md §3 and BRD §6:
  • Input & matter scoping
  • RAG knowledge references, retrieved chunks, vector-index metadata
  • Agent outputs (clauses, deviations, obligations)
  • Control & validation status, node history, exception routing
  • Human review (Counsel decision, rationale, reviewer_id, timestamp)
  • Final report & error message
"""

from __future__ import annotations

from typing import Any, TypedDict


class ContractReviewState(TypedDict, total=False):
    # ── Input ─────────────────────────────────────────────────────────────────
    matter_id: str
    contract_id: str
    raw_text: str
    source_file: str
    playbook_matter_id: str            # namespace for approved playbooks (default GLOBAL_PLAYBOOK)

    # ── RAG ───────────────────────────────────────────────────────────────────
    knowledge_references: list[str]
    retrieved_chunks: list[dict[str, Any]]   # top-3 chunks per clause with citation metadata
    vector_index_metadata: dict[str, Any]

    # ── Agent Outputs ─────────────────────────────────────────────────────────
    clauses: list[dict[str, Any]]            # {clause_id, clause_type, source_text, page}
    deviations: list[dict[str, Any]]         # {clause_id, clause_type, status, description, contract_citation, playbook_citation, ...}
    obligations: list[dict[str, Any]]        # {obligation_id, clause_id, party, owner, due_date, renewal_terms, notice_details, amount, uncertain, ...}

    # ── Control ───────────────────────────────────────────────────────────────
    validation_status: str                   # PASS | FAIL | ERROR
    validation_errors: list[str]
    workflow_status: str                     # IN_PROGRESS | MANUAL_REVIEW | AWAITING_REVIEW | APPROVED | REJECTED | COMPLETED | ERROR
    node_history: list[str]
    route_to_manual_review: bool

    # ── Human Review ──────────────────────────────────────────────────────────
    counsel_decision: str | None             # APPROVED | REJECTED | None
    counsel_rationale: str | None
    counsel_reviewer_id: str | None
    reviewed_at: str | None

    # ── Output ────────────────────────────────────────────────────────────────
    final_report: dict[str, Any] | None
    error_message: str | None

