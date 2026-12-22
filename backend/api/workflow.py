"""
api/workflow.py
───────────────
REST endpoints for starting, inspecting, and retrieving reports from
LangGraph contract review workflow runs.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import db_models
from backend.schemas.api_schemas import (
    ErrorResponse,
    FinalReportResponse,
    WorkflowDetailResponse,
    WorkflowStartRequest,
    WorkflowStatusResponse,
)
from backend.services.workflow_service import start_workflow_run

router = APIRouter(prefix="/workflow", tags=["Workflow"])


def _to_status_response(run: db_models.WorkflowRun) -> WorkflowStatusResponse:
    return WorkflowStatusResponse(
        run_id=run.id,
        matter_id=run.matter_id,
        contract_id=run.contract_id,
        status=run.status,
        validation_status=run.validation_status,
        node_history=json.loads(run.node_history_json or "[]"),
        error_message=run.error_message,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get(
    "",
    response_model=list[WorkflowStatusResponse],
    summary="List workflow runs (optionally filtered by matter_id)",
)
def list_workflows(matter_id: str | None = None, db: Session = Depends(get_db)):
    query = db.query(db_models.WorkflowRun)
    if matter_id:
        query = query.filter_by(matter_id=matter_id)
    runs = query.order_by(db_models.WorkflowRun.started_at.desc()).all()
    return [_to_status_response(r) for r in runs]


@router.post(
    "/start",
    response_model=WorkflowStatusResponse,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"model": ErrorResponse}, 400: {"model": ErrorResponse}},
    summary="Start the 8-node LangGraph review workflow for a contract",
)
def start_workflow(payload: WorkflowStartRequest, db: Session = Depends(get_db)):
    matter = db.get(db_models.Matter, payload.matter_id)
    if not matter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Matter '{payload.matter_id}' not found.",
        )

    contract = db.get(db_models.Contract, payload.contract_id)
    if not contract or contract.matter_id != payload.matter_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contract '{payload.contract_id}' not found in matter '{payload.matter_id}'.",
        )

    run = start_workflow_run(
        db=db,
        matter_id=payload.matter_id,
        contract=contract,
        playbook_matter_id=payload.playbook_matter_id,
    )
    return _to_status_response(run)


@router.get(
    "/{run_id}/status",
    response_model=WorkflowStatusResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get workflow execution status and node history",
)
def get_workflow_status(run_id: str, db: Session = Depends(get_db)):
    run = db.get(db_models.WorkflowRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run '{run_id}' not found.",
        )
    return _to_status_response(run)


@router.get(
    "/{run_id}/state",
    response_model=WorkflowDetailResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get full workflow state including deviations, obligations, evidence, and audit logs",
)
def get_workflow_state(run_id: str, db: Session = Depends(get_db)):
    run = db.get(db_models.WorkflowRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run '{run_id}' not found.",
        )

    deviations = db.query(db_models.Deviation).filter_by(workflow_run_id=run_id).all()
    obligations = db.query(db_models.Obligation).filter_by(workflow_run_id=run_id).all()
    evidence = db.query(db_models.RetrievedEvidence).filter_by(workflow_run_id=run_id).all()
    audit_logs = (
        db.query(db_models.AuditLog)
        .filter_by(workflow_run_id=run_id)
        .order_by(db_models.AuditLog.timestamp)
        .all()
    )

    base = _to_status_response(run)
    return WorkflowDetailResponse(
        **base.model_dump(),
        deviations=deviations,
        obligations=obligations,
        evidence=evidence,
        audit_logs=audit_logs,
    )


@router.get(
    "/{run_id}/report",
    response_model=FinalReportResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    summary="Retrieve the final evidence-linked report (blocked until Counsel Review APPROVED)",
)
def get_workflow_report(run_id: str, db: Session = Depends(get_db)):
    run = db.get(db_models.WorkflowRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run '{run_id}' not found.",
        )

    if run.status != "COMPLETED" or not run.final_report_json:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Final report is unavailable: Counsel Review approval is required.",
        )

    return FinalReportResponse(
        run_id=run.id,
        matter_id=run.matter_id,
        contract_id=run.contract_id,
        status=run.status,
        report=json.loads(run.final_report_json),
    )

