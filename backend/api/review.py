"""
api/review.py
─────────────
REST endpoint for the Human-in-the-Loop Counsel Review Gate.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import db_models
from backend.schemas.api_schemas import (
    CounselDecisionRequest,
    ErrorResponse,
    WorkflowStatusResponse,
)
from backend.services.workflow_service import submit_counsel_decision

router = APIRouter(prefix="/workflow", tags=["Counsel Review"])


@router.post(
    "/{run_id}/counsel-decision",
    response_model=WorkflowStatusResponse,
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Submit authorized legal counsel decision (APPROVED or REJECTED) to resume workflow",
)
def post_counsel_decision(
    run_id: str,
    payload: CounselDecisionRequest,
    db: Session = Depends(get_db),
):
    reviewer = db.get(db_models.User, payload.reviewer_id)
    if not reviewer or reviewer.role not in {"counsel", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Reviewer '{payload.reviewer_id}' is not authorized for counsel decisions (requires 'counsel' or 'admin' role).",
        )

    run = db.get(db_models.WorkflowRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow run '{run_id}' not found.",
        )

    if run.status != "AWAITING_REVIEW":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Workflow run '{run_id}' is in status '{run.status}' and is not awaiting counsel review.",
        )

    updated = submit_counsel_decision(
        db=db,
        run=run,
        decision=payload.decision,
        rationale=payload.rationale,
        reviewer_id=payload.reviewer_id,
    )
    return WorkflowStatusResponse(
        run_id=updated.id,
        matter_id=updated.matter_id,
        contract_id=updated.contract_id,
        status=updated.status,
        validation_status=updated.validation_status,
        node_history=json.loads(updated.node_history_json or "[]"),
        error_message=updated.error_message,
        started_at=updated.started_at,
        completed_at=updated.completed_at,
    )

