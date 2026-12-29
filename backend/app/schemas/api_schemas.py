"""Pydantic v2 request and response schemas for REST API validation."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Customers & Memory
# ---------------------------------------------------------------------------
class CustomerCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: Optional[str] = Field(default=None, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)
    age: Optional[int] = Field(default=None, ge=18, le=100)
    city: Optional[str] = Field(default=None, max_length=100)
    preferred_category: Optional[Literal["health", "term", "motor", "multiple"]] = None
    annual_budget_inr: Optional[float] = Field(default=None, gt=0)
    desired_coverage_inr: Optional[float] = Field(default=None, gt=0)
    existing_policies: List[str] = Field(default_factory=list)
    family_size: Optional[int] = Field(default=None, ge=1, le=15)
    notes: Optional[str] = Field(default=None, max_length=2000)
    consent_to_store_memory: bool = True

    @field_validator("email")
    @classmethod
    def validate_email_simple(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address format")
        return v


class CustomerUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    email: Optional[str] = Field(default=None, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)
    age: Optional[int] = Field(default=None, ge=18, le=100)
    city: Optional[str] = Field(default=None, max_length=100)
    preferred_category: Optional[Literal["health", "term", "motor", "multiple"]] = None
    annual_budget_inr: Optional[float] = Field(default=None, gt=0)
    desired_coverage_inr: Optional[float] = Field(default=None, gt=0)
    existing_policies: Optional[List[str]] = None
    family_size: Optional[int] = Field(default=None, ge=1, le=15)
    notes: Optional[str] = Field(default=None, max_length=2000)
    consent_to_store_memory: Optional[bool] = None


class MemoryItemCreate(BaseModel):
    memory_key: str = Field(min_length=2, max_length=100)
    memory_value: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="preference", max_length=50)
    source: str = Field(default="rm_manual_entry", max_length=120)
    customer_approved: bool = True


class MemoryItemUpdate(BaseModel):
    memory_value: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=50)
    customer_approved: Optional[bool] = None


class MemoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    memory_key: str
    memory_value: str
    category: str
    source: str
    customer_approved: bool
    created_at: datetime
    updated_at: datetime


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    age: Optional[int] = None
    city: Optional[str] = None
    preferred_category: Optional[str] = None
    annual_budget_inr: Optional[float] = None
    desired_coverage_inr: Optional[float] = None
    existing_policies: List[str] = Field(default_factory=list)
    family_size: Optional[int] = None
    notes: Optional[str] = None
    consent_to_store_memory: bool
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime
    memory_items: List[MemoryItemOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------
class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    insurer_name: str
    category: str
    summary: str
    sum_insured_options_inr: List[float] = Field(default_factory=list)
    base_annual_premium_inr: Optional[float] = None
    premium_formula_description: Optional[str] = None
    waiting_period_ped_months: Optional[int] = None
    waiting_period_initial_days: Optional[int] = None
    room_rent_limit: Optional[str] = None
    copay_percent: Optional[float] = None
    entry_age_min: Optional[int] = None
    entry_age_max: Optional[int] = None
    key_benefits: List[str] = Field(default_factory=list)
    key_exclusions: List[str] = Field(default_factory=list)
    claim_process_summary: Optional[str] = None
    riders_available: List[str] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    source_document: Optional[str] = None
    is_synthetic: bool


class ProductCompareRequest(BaseModel):
    product_ids: List[str] = Field(min_length=2, max_length=5)


class ProductCompareResponse(BaseModel):
    products: List[ProductOut]
    comparison_table: List[Dict[str, Any]]
    differences: List[str]
    missing_information: Dict[str, List[str]]
    notice: str


class PremiumEstimateRequest(BaseModel):
    product_id: str
    age: int = Field(ge=18, le=80)
    sum_insured_inr: float = Field(gt=0)
    family_size: int = Field(default=1, ge=1, le=10)
    smoker: bool = False
    city_tier: Literal["tier1", "tier2", "tier3"] = "tier1"
    vehicle_age_years: Optional[int] = Field(default=None, ge=0, le=20)
    vehicle_idv_inr: Optional[float] = Field(default=None, gt=0)


class PremiumEstimateResponse(BaseModel):
    product_id: str
    product_name: str
    category: str
    estimated_annual_premium_inr: float
    estimated_monthly_inr: float
    formula_used: str
    assumptions: List[str]
    is_estimate_only: bool = True
    disclaimer: str


# ---------------------------------------------------------------------------
# Documents & RAG
# ---------------------------------------------------------------------------
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    title: str
    category: str
    file_type: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    embedding_provider: str
    is_synthetic: bool
    status: str
    indexed_at: datetime


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=12)
    category: Optional[str] = None


class DocumentSearchResultOut(BaseModel):
    chunk_id: str
    document_name: str
    title: str
    category: str
    page: int
    section: str
    score: float
    passage: str


# ---------------------------------------------------------------------------
# Chat & Multi-Agent Copilot
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    customer_id: Optional[str] = None
    channel_mode: Literal["rm_copilot", "customer"] = "rm_copilot"
    save_memory_consent: bool = True


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    agent_trace: List[Dict[str, Any]] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)
    guardrail_report: Dict[str, Any] = Field(default_factory=dict)
    mode: str
    requires_human_approval: bool
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: Optional[str] = None
    title: str
    channel_mode: str
    extracted_context: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(ConversationOut):
    messages: List[MessageOut] = Field(default_factory=list)


class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    customer_id: Optional[str] = None
    response: str
    intent: str
    mode: str
    llm_provider: str
    extracted_context: Dict[str, Any]
    missing_information: List[str]
    agent_trace: List[Dict[str, Any]]
    citations: List[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    comparison_table: List[Dict[str, Any]] = Field(default_factory=list)
    sales_draft: Optional[Dict[str, Any]] = None
    guardrail_report: Dict[str, Any]
    requires_human_approval: bool
    approval_request_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Approvals & Drafts
# ---------------------------------------------------------------------------
class FollowUpDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: Optional[str] = None
    conversation_id: Optional[str] = None
    subject: str
    body: str
    channel: str
    objections_addressed: List[str] = Field(default_factory=list)
    next_steps: List[str] = Field(default_factory=list)
    status: str
    sent_externally: bool
    created_at: datetime
    updated_at: datetime


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    request_type: str
    priority: str
    status: str
    title: str
    customer_id: Optional[str] = None
    conversation_id: Optional[str] = None
    followup_draft_id: Optional[str] = None
    draft_content: str
    edited_content: Optional[str] = None
    agent_reasoning_summary: str
    supporting_evidence: List[Dict[str, Any]] = Field(default_factory=list)
    guardrail_flags: List[str] = Field(default_factory=list)
    reviewer_comments: Optional[str] = None
    reviewed_by: Optional[str] = None
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class ApprovalActionRequest(BaseModel):
    action: Literal["approve", "reject", "edit_and_approve"]
    edited_content: Optional[str] = Field(default=None, max_length=10000)
    reviewer_comments: Optional[str] = Field(default=None, max_length=2000)
    reviewed_by: str = Field(default="Relationship Manager", min_length=2, max_length=120)


# ---------------------------------------------------------------------------
# Evaluation & Dashboard
# ---------------------------------------------------------------------------
class EvaluationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    evaluation_type: str
    llm_mode: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    metrics: Dict[str, float]
    failure_categories: Dict[str, int]
    case_results: List[Dict[str, Any]]
    report_path: Optional[str] = None
    created_at: datetime


class DashboardSummaryOut(BaseModel):
    total_customers: int
    total_conversations: int
    pending_approvals: int
    total_approvals: int
    documents_indexed: int
    total_products: int
    llm_mode: str
    embedding_provider: str
    vector_store_backend: str
    latest_evaluation: Optional[Dict[str, Any]] = None
    recent_approvals: List[Dict[str, Any]] = Field(default_factory=list)
    disclaimer: str
