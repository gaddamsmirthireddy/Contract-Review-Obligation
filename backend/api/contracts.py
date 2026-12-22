"""
api/contracts.py
────────────────
REST endpoints for Contract upload and clause inspection.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.core.config import get_settings
from backend.db.database import get_db
from backend.models import db_models
from backend.rag.loader import ALLOWED_EXTENSIONS
from backend.schemas.api_schemas import ClauseResponse, ContractResponse, ErrorResponse

router = APIRouter(prefix="/contracts", tags=["Contracts"])


@router.post(
    "/upload",
    response_model=ContractResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
    summary="Upload a synthetic contract (PDF, CSV, or JSON) scoped to a matter",
)
async def upload_contract(
    matter_id: str = Form(...),
    parties: str = Form(default=""),
    effective_date: str = Form(default=""),
    expiry_date: str = Form(default=""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    matter = db.get(db_models.Matter, matter_id)
    if not matter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Matter '{matter_id}' not found.",
        )

    original_name = Path(file.filename or "contract").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
        )

    settings = get_settings()
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB.",
        )

    safe_filename = f"{uuid.uuid4().hex}_{original_name}"
    dest_path = (Path(settings.UPLOAD_DIR) / safe_filename).resolve()
    dest_path.write_bytes(content)

    contract = db_models.Contract(
        matter_id=matter_id,
        filename=original_name,
        file_path=str(dest_path),
        parties=parties.strip(),
        effective_date=effective_date.strip(),
        expiry_date=expiry_date.strip(),
        status="UPLOADED",
    )
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


@router.get(
    "/{contract_id}",
    response_model=ContractResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get contract metadata by ID",
)
def get_contract(contract_id: str, db: Session = Depends(get_db)):
    contract = db.get(db_models.Contract, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contract '{contract_id}' not found.",
        )
    return contract


@router.get(
    "/{contract_id}/clauses",
    response_model=list[ClauseResponse],
    responses={404: {"model": ErrorResponse}},
    summary="List segmented clauses for a contract",
)
def get_contract_clauses(contract_id: str, db: Session = Depends(get_db)):
    contract = db.get(db_models.Contract, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contract '{contract_id}' not found.",
        )
    return (
        db.query(db_models.Clause)
        .filter_by(contract_id=contract_id)
        .order_by(db_models.Clause.clause_code)
        .all()
    )

