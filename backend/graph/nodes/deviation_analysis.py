"""
graph/nodes/deviation_analysis.py
─────────────────────────────────
Node 4: Deviation Analysis Node

Responsibilities (BRD §5.2 & §7):
  • Compare segmented clauses against their retrieved top-3 playbook evidence.
  • Uses a SINGLE batched LLM call for all evidenced clauses (minimizing API
    requests and staying well within free-tier rate limits).
  • If evidence_status == NOT_EVIDENCED → do NOT call LLM to invent a standard;
    record status="NOT_EVIDENCED" and flag for manual review.
  • Include both contract_citation and playbook_citation on every deviation.
  • On LLM failure → route to controlled manual-review path.
"""

from __future__ import annotations

from typing import Any

from loguru import logger

from backend.graph.llm import invoke_llm_json
from backend.graph.state import ContractReviewState
from backend.rag.retriever import EvidenceStatus

_DEVIATION_SYSTEM_PROMPT = (
    "You are an evidence-grounded legal contract deviation analyst. "
    "Compare EACH contract clause ONLY against its provided approved playbook evidence. "
    "Return ONLY a JSON array of objects, one per clause, each with keys: "
    '"clause_id" (matching the input clause_id), '
    '"status" ("COMPLIANT" | "DEVIATION" | "INSUFFICIENT_EVIDENCE"), '
    '"description" (concise explanation grounded in evidence), '
    '"contract_citation" (exact short quote from the contract clause), and '
    '"playbook_citation" (citation_ref and short quote from the playbook evidence). '
    "Never invent standards not present in the evidence."
)


def _format_evidence_block(rec: dict[str, Any]) -> str:
    chunks = rec.get("chunks") or []
    prefix = ""
    if rec.get("evidence_status") == EvidenceStatus.INSUFFICIENT_EVIDENCE:
        prefix = "⚠️ INSUFFICIENT EVIDENCE — use only the partial matches below.\n"
    return prefix + "\n\n".join(
        f"{c['citation_ref']}\n{c['text']}" for c in chunks
    )


def deviation_analysis_node(state: ContractReviewState) -> dict[str, Any]:
    """Compare all clauses against retrieved playbook evidence in a single batched LLM call."""
    history = list(state.get("node_history") or [])
    history.append("Deviation Analysis Node")

    clauses = state.get("clauses") or []
    retrieved = state.get("retrieved_chunks") or []
    evidence_by_clause = {r["clause_id"]: r for r in retrieved}

    deviations_by_id: dict[str, dict[str, Any]] = {}
    evidenced_items: list[tuple[dict[str, Any], dict[str, Any]]] = []

    # 1. Separate NOT_EVIDENCED clauses (deterministic, 0 LLM calls)
    for clause in clauses:
        cid = clause["clause_id"]
        rec = evidence_by_clause.get(
            cid, {"evidence_status": EvidenceStatus.NOT_EVIDENCED, "chunks": []}
        )
        status = rec.get("evidence_status", EvidenceStatus.NOT_EVIDENCED)

        if status == EvidenceStatus.NOT_EVIDENCED or not rec.get("chunks"):
            deviations_by_id[cid] = {
                "clause_id": cid,
                "clause_type": clause["clause_type"],
                "status": EvidenceStatus.NOT_EVIDENCED,
                "description": (
                    "No approved playbook evidence met the similarity threshold; "
                    "flagged for manual counsel review."
                ),
                "contract_citation": clause["source_text"][:160],
                "playbook_citation": "NOT_EVIDENCED",
                "evidence_chunks": [],
            }
        else:
            evidenced_items.append((clause, rec))

    # 2. Batch all evidenced clauses into ONE LLM request
    try:
        if evidenced_items:
            sections: list[str] = []
            for clause, rec in evidenced_items:
                sections.append(
                    f"=== CLAUSE {clause['clause_id']} ({clause['clause_type']}) ===\n"
                    f"CONTRACT TEXT:\n{clause['source_text']}\n\n"
                    f"APPROVED PLAYBOOK EVIDENCE:\n{_format_evidence_block(rec)}"
                )

            batched_prompt = (
                f"Analyze the following {len(evidenced_items)} contract clauses "
                f"and return a JSON array with one result object per clause_id:\n\n"
                + "\n\n---\n\n".join(sections)
            )
            parsed = invoke_llm_json(_DEVIATION_SYSTEM_PROMPT, batched_prompt)

            if isinstance(parsed, dict):
                parsed_list = [parsed]
            elif isinstance(parsed, list):
                parsed_list = parsed
            else:
                raise ValueError("Deviation analysis LLM output must be a JSON array or object.")

            parsed_by_id = {
                str(item.get("clause_id")): item
                for item in parsed_list
                if isinstance(item, dict) and item.get("clause_id")
            }
            fallback_single = parsed_list[0] if len(parsed_list) == 1 and isinstance(parsed_list[0], dict) else None

            for clause, rec in evidenced_items:
                cid = clause["clause_id"]
                item = parsed_by_id.get(cid) or fallback_single or {}
                top_citation = rec["chunks"][0]["citation_ref"]
                deviations_by_id[cid] = {
                    "clause_id": cid,
                    "clause_type": clause["clause_type"],
                    "status": str(item.get("status") or "DEVIATION"),
                    "description": str(item.get("description") or "").strip(),
                    "contract_citation": str(
                        item.get("contract_citation") or clause["source_text"][:160]
                    ).strip(),
                    "playbook_citation": str(
                        item.get("playbook_citation") or top_citation
                    ).strip(),
                    "evidence_chunks": rec["chunks"],
                }

        ordered_deviations = [deviations_by_id[c["clause_id"]] for c in clauses]
        logger.info(
            f"[Deviation Analysis] Analyzed {len(ordered_deviations)} clauses "
            f"({1 if evidenced_items else 0} LLM call)."
        )
        return {
            "deviations": ordered_deviations,
            "node_history": history,
            "route_to_manual_review": False,
        }
    except Exception as exc:
        msg = f"Deviation analysis failed: {exc}"
        logger.error(f"[Deviation Analysis] {msg} → routing to manual review.")
        return {
            "node_history": history,
            "workflow_status": "MANUAL_REVIEW",
            "validation_status": "ERROR",
            "validation_errors": [msg],
            "route_to_manual_review": True,
            "error_message": msg,
        }
