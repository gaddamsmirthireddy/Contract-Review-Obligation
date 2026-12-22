"""
models/db_models.py
───────────────────
SQLAlchemy ORM models for all Core Data Entities defined in BRD §9 & architecture.md §5:
  User, Matter, Contract, Clause, PlaybookRule, RetrievedEvidence,
  Deviation, Obligation, CounselDecision, KnowledgeDocument,
  WorkflowRun, ValidationResult, AuditLog.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="counsel")  # admin | counsel | business_user | compliance
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Matter(Base):
    __tablename__ = "matters"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    contracts: Mapped[list["Contract"]] = relationship(back_populates="matter", cascade="all, delete-orphan")


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    matter_id: Mapped[str] = mapped_column(String(64), ForeignKey("matters.id"), index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    parties: Mapped[str] = mapped_column(String(500), default="")
    effective_date: Mapped[str] = mapped_column(String(32), default="")
    expiry_date: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(40), default="UPLOADED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    matter: Mapped["Matter"] = relationship(back_populates="contracts")
    clauses: Mapped[list["Clause"]] = relationship(back_populates="contract", cascade="all, delete-orphan")


class Clause(Base):
    __tablename__ = "clauses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    contract_id: Mapped[str] = mapped_column(String(64), ForeignKey("contracts.id"), index=True, nullable=False)
    clause_code: Mapped[str] = mapped_column(String(64), nullable=False)
    clause_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, default=1)

    contract: Mapped["Contract"] = relationship(back_populates="clauses")


class PlaybookRule(Base):
    __tablename__ = "playbook_rules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    clause_type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0")
    approved_date: Mapped[str] = mapped_column(String(32), default="")


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0")
    vector_index_ref: Mapped[str] = mapped_column(String(120), default="GLOBAL_PLAYBOOK")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    matter_id: Mapped[str] = mapped_column(String(64), ForeignKey("matters.id"), index=True, nullable=False)
    contract_id: Mapped[str] = mapped_column(String(64), ForeignKey("contracts.id"), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="IN_PROGRESS")
    validation_status: Mapped[str] = mapped_column(String(40), default="PENDING")
    node_history_json: Mapped[str] = mapped_column(Text, default="[]")
    model_config_json: Mapped[str] = mapped_column(Text, default="{}")
    final_report_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RetrievedEvidence(Base):
    __tablename__ = "retrieved_evidence"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    clause_code: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_id: Mapped[str] = mapped_column(String(128), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(500), nullable=False)
    citation: Mapped[str] = mapped_column(String(500), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class Deviation(Base):
    __tablename__ = "deviations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    clause_code: Mapped[str] = mapped_column(String(64), nullable=False)
    clause_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    contract_citation: Mapped[str] = mapped_column(Text, default="")
    playbook_citation: Mapped[str] = mapped_column(Text, default="")


class Obligation(Base):
    __tablename__ = "obligations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    obligation_code: Mapped[str] = mapped_column(String(64), nullable=False)
    clause_code: Mapped[str] = mapped_column(String(64), nullable=False)
    obligation_summary: Mapped[str] = mapped_column(Text, default="")
    party: Mapped[str] = mapped_column(String(200), default="UNCERTAIN")
    owner: Mapped[str] = mapped_column(String(200), default="UNCERTAIN")
    due_date: Mapped[str] = mapped_column(String(32), default="UNCERTAIN")
    renewal_terms: Mapped[str] = mapped_column(Text, default="UNCERTAIN")
    notice_details: Mapped[str] = mapped_column(Text, default="UNCERTAIN")
    amount: Mapped[str] = mapped_column(String(64), default="N/A")
    uncertain: Mapped[bool] = mapped_column(Boolean, default=False)


class CounselDecision(Base):
    __tablename__ = "counsel_decisions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    matter_id: Mapped[str] = mapped_column(String(64), ForeignKey("matters.id"), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(120), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVED | REJECTED
    rationale: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    node_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    errors_json: Mapped[str] = mapped_column(Text, default="[]")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_uuid)
    workflow_run_id: Mapped[str] = mapped_column(String(64), ForeignKey("workflow_runs.id"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), default="system")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

