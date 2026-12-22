"""
schemas/api_schemas.py
──────────────────────
Strict Pydantic v2 DTOs for the versioned REST API (/api/v1).
Includes standardized error envelope, pagination/list wrappers, and field validation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ── Standard Error Envelope (RFC 7807-inspired) ───────────────────────────────

class ErrorResponse(BaseModel):
    error_code: str = Field(..., examples=["RESOURCE_NOT_FOUND"])
    message: str = Field(..., examples=["Matter not found."])
    details: Any | None = None
    request_id: str | None = None


# ── Matters ───────────────────────────────────────────────────────────────────

class MatterCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200, description="Short title of the legal matter.")
    description: str = Field(default="", max_length=2000)
    created_by: str | None = Field(default="user-business-1")


class MatterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    created_by: str | None
    created_at: datetime


# ── Contracts & Clauses ───────────────────────────────────────────────────────

class ClauseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    contract_id: str
    clause_code: str
    clause_type: str
    source_text: str
    page_number: int


class ContractResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    matter_id: str
    filename: str
    parties: str
    effective_date: str
    expiry_date: str
    status: str
    created_at: datetime


# ── Workflow ──────────────────────────────────────────────────────────────────

class WorkflowStartRequest(BaseModel):
    matter_id: str = Field(..., min_length=1)
    contract_id: str = Field(..., min_length=1)
    playbook_matter_id: str = Field(default="GLOBAL_PLAYBOOK")


class CounselDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    rationale: str = Field(..., min_length=3, max_length=2000)
    reviewer_id: str = Field(default="user-counsel-1", min_length=1, max_length=120)


class EvidenceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    clause_code: str
    chunk_id: str
    score: float
    source: str
    citation: str
    text: str


class DeviationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    clause_code: str
    clause_type: str
    status: str
    description: str
    contract_citation: str
    playbook_citation: str


class ObligationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    obligation_code: str
    clause_code: str
    obligation_summary: str
    party: str
    owner: str
    due_date: str
    renewal_terms: str
    notice_details: str
    amount: str
    uncertain: bool


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    event_type: str
    description: str
    actor_id: str
    timestamp: datetime


class WorkflowStatusResponse(BaseModel):
    run_id: str
    matter_id: str
    contract_id: str
    status: str
    validation_status: str
    node_history: list[str]
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None


class WorkflowDetailResponse(WorkflowStatusResponse):
    deviations: list[DeviationResponse] = []
    obligations: list[ObligationResponse] = []
    evidence: list[EvidenceItemResponse] = []
    audit_logs: list[AuditLogResponse] = []


class FinalReportResponse(BaseModel):
    run_id: str
    matter_id: str
    contract_id: str
    status: str
    report: dict[str, Any]

