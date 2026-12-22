"""
services/workflow_service.py
────────────────────────────
Orchestrates LangGraph execution, persists domain artifacts (clauses,
retrieved evidence, deviations, obligations, validation results, counsel
decisions, audit logs), and enforces the Counsel Review gate.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from langgraph.types import Command  # type: ignore
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.graph.graph import build_contract_review_graph
from backend.models import db_models

# Single shared compiled graph instance with MemorySaver checkpointer
_compiled_graph = build_contract_review_graph()


def _log_audit(
    db: Session,
    workflow_run_id: str,
    event_type: str,
    description: str,
    actor_id: str = "system",
) -> None:
    db.add(
        db_models.AuditLog(
            workflow_run_id=workflow_run_id,
            event_type=event_type,
            description=description,
            actor_id=actor_id,
        )
    )


def _persist_graph_outputs(
    db: Session,
    run: db_models.WorkflowRun,
    contract: db_models.Contract,
    state: dict[str, Any],
) -> None:
    """Persist clauses, evidence, deviations, obligations, and validation results."""
    # Clear any prior rows for idempotency if re-saved
    db.query(db_models.Clause).filter_by(contract_id=contract.id).delete()
    db.query(db_models.RetrievedEvidence).filter_by(workflow_run_id=run.id).delete()
    db.query(db_models.Deviation).filter_by(workflow_run_id=run.id).delete()
    db.query(db_models.Obligation).filter_by(workflow_run_id=run.id).delete()

    for c in state.get("clauses") or []:
        db.add(
            db_models.Clause(
                contract_id=contract.id,
                clause_code=c.get("clause_id", ""),
                clause_type=c.get("clause_type", "general"),
                source_text=c.get("source_text", ""),
                page_number=int(c.get("page") or 1),
            )
        )

    for rec in state.get("retrieved_chunks") or []:
        cid = rec.get("clause_id", "")
        for chunk in rec.get("chunks") or []:
            db.add(
                db_models.RetrievedEvidence(
                    workflow_run_id=run.id,
                    clause_code=cid,
                    chunk_id=chunk.get("chunk_id", ""),
                    score=float(chunk.get("score") or 0.0),
                    source=chunk.get("source", ""),
                    citation=chunk.get("citation_ref", ""),
                    text=chunk.get("text", ""),
                )
            )

    for dev in state.get("deviations") or []:
        db.add(
            db_models.Deviation(
                workflow_run_id=run.id,
                clause_code=dev.get("clause_id", ""),
                clause_type=dev.get("clause_type", ""),
                status=dev.get("status", "DEVIATION"),
                description=dev.get("description", ""),
                contract_citation=dev.get("contract_citation", ""),
                playbook_citation=dev.get("playbook_citation", ""),
            )
        )

    for obl in state.get("obligations") or []:
        db.add(
            db_models.Obligation(
                workflow_run_id=run.id,
                obligation_code=obl.get("obligation_id", ""),
                clause_code=obl.get("clause_id", ""),
                obligation_summary=obl.get("obligation_summary", ""),
                party=obl.get("party", "UNCERTAIN"),
                owner=obl.get("owner", "UNCERTAIN"),
                due_date=obl.get("due_date", "UNCERTAIN"),
                renewal_terms=obl.get("renewal_terms", "UNCERTAIN"),
                notice_details=obl.get("notice_details", "UNCERTAIN"),
                amount=obl.get("amount", "N/A"),
                uncertain=bool(obl.get("uncertain", False)),
            )
        )

    db.add(
        db_models.ValidationResult(
            workflow_run_id=run.id,
            node_name="Validation Node",
            status=state.get("validation_status", "PENDING"),
            errors_json=json.dumps(state.get("validation_errors") or []),
        )
    )


def start_workflow_run(
    db: Session,
    matter_id: str,
    contract: db_models.Contract,
    playbook_matter_id: str,
) -> db_models.WorkflowRun:
    """Create a WorkflowRun record and execute LangGraph up to Counsel Review or completion."""
    settings = get_settings()
    run_id = str(uuid.uuid4())
    thread_id = f"thread-{run_id}"

    model_cfg = {
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL,
        "embedding_model": settings.EMBEDDING_MODEL,
        "vector_store": settings.VECTOR_STORE,
    }

    run = db_models.WorkflowRun(
        id=run_id,
        matter_id=matter_id,
        contract_id=contract.id,
        thread_id=thread_id,
        status="IN_PROGRESS",
        model_config_json=json.dumps(model_cfg),
    )
    db.add(run)
    _log_audit(db, run.id, "WORKFLOW_STARTED", f"Started review for contract '{contract.filename}'.")
    db.commit()

    config = {"configurable": {"thread_id": thread_id}}
    result_state = _compiled_graph.invoke(
        {
            "matter_id": matter_id,
            "contract_id": contract.id,
            "source_file": contract.file_path,
            "playbook_matter_id": playbook_matter_id,
        },
        config=config,
    )

    _persist_graph_outputs(db, run, contract, result_state)

    run.status = result_state.get("workflow_status", "IN_PROGRESS")
    run.validation_status = result_state.get("validation_status", "PENDING")
    run.node_history_json = json.dumps(result_state.get("node_history") or [])
    run.error_message = result_state.get("error_message")
    contract.status = run.status

    if run.status in {"MANUAL_REVIEW", "ERROR"}:
        run.completed_at = datetime.now(timezone.utc)

    for node_name in result_state.get("node_history") or []:
        _log_audit(db, run.id, "NODE_EXECUTED", f"Executed {node_name}.")

    db.commit()
    db.refresh(run)
    return run


def submit_counsel_decision(
    db: Session,
    run: db_models.WorkflowRun,
    decision: str,
    rationale: str,
    reviewer_id: str,
) -> db_models.WorkflowRun:
    """Resume paused LangGraph at Counsel Review Node with human decision."""
    config = {"configurable": {"thread_id": run.thread_id}}

    final_state = _compiled_graph.invoke(
        Command(
            resume={
                "decision": decision,
                "rationale": rationale,
                "reviewer_id": reviewer_id,
            }
        ),
        config=config,
    )

    db.add(
        db_models.CounselDecision(
            workflow_run_id=run.id,
            matter_id=run.matter_id,
            reviewer_id=reviewer_id,
            decision=decision,
            rationale=rationale,
        )
    )

    run.status = final_state.get("workflow_status", decision)
    run.node_history_json = json.dumps(final_state.get("node_history") or [])
    run.completed_at = datetime.now(timezone.utc)
    if final_state.get("final_report"):
        run.final_report_json = json.dumps(final_state["final_report"])

    contract = db.get(db_models.Contract, run.contract_id)
    if contract:
        contract.status = run.status

    _log_audit(
        db,
        run.id,
        "COUNSEL_DECISION",
        f"Counsel '{reviewer_id}' recorded {decision}: {rationale}",
        actor_id=reviewer_id,
    )
    db.commit()
    db.refresh(run)
    return run

