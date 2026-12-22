"""
api/matters.py
──────────────
REST endpoints for Legal Matter management.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.models import db_models
from backend.schemas.api_schemas import ContractResponse, ErrorResponse, MatterCreate, MatterResponse

router = APIRouter(prefix="/matters", tags=["Matters"])


@router.post(
    "",
    response_model=MatterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new legal matter",
)
def create_matter(payload: MatterCreate, db: Session = Depends(get_db)):
    matter = db_models.Matter(
        name=payload.name.strip(),
        description=payload.description.strip(),
        created_by=payload.created_by,
    )
    db.add(matter)
    db.commit()
    db.refresh(matter)
    return matter


@router.get(
    "",
    response_model=list[MatterResponse],
    summary="List legal matters",
)
def list_matters(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return (
        db.query(db_models.Matter)
        .order_by(db_models.Matter.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/{matter_id}",
    response_model=MatterResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get a single legal matter by ID",
)
def get_matter(matter_id: str, db: Session = Depends(get_db)):
    matter = db.get(db_models.Matter, matter_id)
    if not matter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Matter '{matter_id}' not found.",
        )
    return matter


@router.get(
    "/{matter_id}/contracts",
    response_model=list[ContractResponse],
    responses={404: {"model": ErrorResponse}},
    summary="List contracts belonging to a matter",
)
def list_matter_contracts(matter_id: str, db: Session = Depends(get_db)):
    matter = db.get(db_models.Matter, matter_id)
    if not matter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Matter '{matter_id}' not found.",
        )
    return (
        db.query(db_models.Contract)
        .filter_by(matter_id=matter_id)
        .order_by(db_models.Contract.created_at.desc())
        .all()
    )

