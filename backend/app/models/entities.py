"""SQLAlchemy ORM models for the AI Relationship Manager platform."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class Customer(Base):
    """Synthetic customer profile persisted for long-term relationship management."""

    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, unique=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    preferred_category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    annual_budget_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    desired_coverage_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    existing_policies: Mapped[List[str]] = mapped_column(JSON, default=list)
    family_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consent_to_store_memory: Mapped[bool] = mapped_column(Boolean, default=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    memory_items: Mapped[List["MemoryItem"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
    conversations: Mapped[List["Conversation"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )


class MemoryItem(Base):
    """Customer-approved long-term memory entry with timestamp and provenance."""

    __tablename__ = "memory_items"
    __table_args__ = (UniqueConstraint("customer_id", "memory_key", name="uq_customer_memory_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    memory_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    memory_value: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="preference")
    source: Mapped[str] = mapped_column(String(120), default="conversation")
    customer_approved: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    customer: Mapped[Customer] = relationship(back_populates="memory_items")


class Product(Base):
    """Structured synthetic insurance product catalog entry."""

    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    insurer_name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # health|term|motor
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    sum_insured_options_inr: Mapped[List[float]] = mapped_column(JSON, default=list)
    base_annual_premium_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    premium_formula_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    waiting_period_ped_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    waiting_period_initial_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    room_rent_limit: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    copay_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    entry_age_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    entry_age_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    key_benefits: Mapped[List[str]] = mapped_column(JSON, default=list)
    key_exclusions: Mapped[List[str]] = mapped_column(JSON, default=list)
    claim_process_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    riders_available: Mapped[List[str]] = mapped_column(JSON, default=list)
    missing_fields: Mapped[List[str]] = mapped_column(JSON, default=list)
    source_document: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Conversation(Base):
    """Multi-turn conversation session between a user/RM and the copilot."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), default="Insurance Advisory Session")
    channel_mode: Mapped[str] = mapped_column(String(40), default="rm_copilot")  # customer|rm_copilot
    extracted_context: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    customer: Mapped[Optional[Customer]] = relationship(back_populates="conversations")
    messages: Mapped[List["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )


class Message(Base):
    """Single message within a conversation with full agent trace metadata."""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user|assistant|system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    agent_trace: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    citations: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    tool_calls: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    guardrail_report: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    mode: Mapped[str] = mapped_column(String(30), default="demonstration")
    requires_human_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class DocumentRecord(Base):
    """Metadata record for an uploaded or seeded policy document in the RAG store."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    filename: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="general", index=True)
    file_type: Mapped[str] = mapped_column(String(20), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    embedding_provider: Mapped[str] = mapped_column(String(60), default="local_hybrid")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="indexed")
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class FollowUpDraft(Base):
    """Customer-facing follow-up draft requiring human approval before sending."""

    __tablename__ = "followup_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    conversation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(220), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(40), default="email")  # email|whatsapp|call_script
    objections_addressed: Mapped[List[str]] = mapped_column(JSON, default=list)
    next_steps: Mapped[List[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="draft_pending_approval")
    sent_externally: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ApprovalRequest(Base):
    """Human-in-the-loop review and approval queue item."""

    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_type: Mapped[str] = mapped_column(
        String(60), nullable=False, index=True
    )  # followup_draft|product_recommendation|unsupported_answer|missing_info|high_risk_escalation
    priority: Mapped[str] = mapped_column(String(20), default="medium")  # low|medium|high
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)  # pending|approved|rejected|edited_and_approved
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    conversation_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    followup_draft_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("followup_drafts.id", ondelete="SET NULL"), nullable=True
    )
    draft_content: Mapped[str] = mapped_column(Text, nullable=False)
    edited_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    agent_reasoning_summary: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    guardrail_flags: Mapped[List[str]] = mapped_column(JSON, default=list)
    reviewer_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationRun(Base):
    """Persisted automated evaluation run result."""

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    evaluation_type: Mapped[str] = mapped_column(String(40), default="automated_deterministic")
    llm_mode: Mapped[str] = mapped_column(String(40), default="demo")
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[Dict[str, float]] = mapped_column(JSON, default=dict)
    failure_categories: Mapped[Dict[str, int]] = mapped_column(JSON, default=dict)
    case_results: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    report_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    """Immutable audit log for security-relevant and approval actions."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(String(120), default="system")
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
