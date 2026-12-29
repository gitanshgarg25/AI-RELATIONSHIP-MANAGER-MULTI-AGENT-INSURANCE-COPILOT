"""Validated, logged, real business tools invoked by the multi-agent system.

Every tool returns a structured dict via ToolResult, performs Pydantic input validation,
handles exceptions gracefully, logs execution details, and interacts with real DB/vector stores.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config.logging_config import get_logger
from app.guardrails.checks import redact_pii_text
from app.memory.memory_manager import MemoryManager
from app.models.entities import ApprovalRequest, AuditLog, Customer, FollowUpDraft, Product
from app.rag.vector_store import PolicyVectorStore, get_vector_store

logger = get_logger(__name__)


@dataclass
class ToolResult:
    tool_name: str
    success: bool
    data: Any = None
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "warnings": self.warnings,
            "latency_ms": round(self.latency_ms, 2),
        }


def _log_tool(result: ToolResult) -> Dict[str, Any]:
    logger.info(
        f"Tool executed: {result.tool_name} (success={result.success})",
        extra={
            "extra_fields": {
                "tool_name": result.tool_name,
                "success": result.success,
                "latency_ms": round(result.latency_ms, 2),
                "error": result.error,
            }
        },
    )
    return result.to_dict()


# ---------------------------------------------------------------------------
# Tool Input Validation Schemas
# ---------------------------------------------------------------------------
class SearchPolicyInput(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=12)
    category: Optional[str] = None


class CompareProductsInput(BaseModel):
    product_ids: List[str] = Field(min_length=2, max_length=5)


class GetProductInput(BaseModel):
    product_id: str = Field(min_length=2, max_length=64)


class CalculatePremiumInput(BaseModel):
    product_id: str = Field(min_length=2, max_length=64)
    age: int = Field(ge=18, le=80)
    sum_insured_inr: float = Field(gt=0)
    family_size: int = Field(default=1, ge=1, le=10)
    smoker: bool = False
    city_tier: str = Field(default="tier1")
    vehicle_age_years: Optional[int] = Field(default=None, ge=0, le=20)
    vehicle_idv_inr: Optional[float] = Field(default=None, gt=0)


class SaveCustomerProfileInput(BaseModel):
    customer_id: Optional[str] = None
    full_name: Optional[str] = Field(default=None, max_length=160)
    age: Optional[int] = Field(default=None, ge=18, le=100)
    city: Optional[str] = Field(default=None, max_length=100)
    preferred_category: Optional[str] = None
    annual_budget_inr: Optional[float] = Field(default=None, gt=0)
    desired_coverage_inr: Optional[float] = Field(default=None, gt=0)
    family_size: Optional[int] = Field(default=None, ge=1, le=15)
    existing_policies: Optional[List[str]] = None
    memory_updates: Dict[str, str] = Field(default_factory=dict)
    source: str = "conversation"
    consent_granted: bool = True


class RetrieveCustomerInput(BaseModel):
    customer_id: str = Field(min_length=2, max_length=64)


class CreateFollowUpDraftInput(BaseModel):
    customer_id: Optional[str] = None
    conversation_id: Optional[str] = None
    subject: str = Field(min_length=3, max_length=220)
    body: str = Field(min_length=10, max_length=8000)
    channel: str = Field(default="email")
    objections_addressed: List[str] = Field(default_factory=list)
    next_steps: List[str] = Field(default_factory=list)


class CreateHumanReviewInput(BaseModel):
    request_type: str = Field(min_length=3, max_length=60)
    priority: str = Field(default="medium")
    title: str = Field(min_length=3, max_length=240)
    draft_content: str = Field(min_length=1, max_length=10000)
    agent_reasoning_summary: str = Field(min_length=5, max_length=4000)
    customer_id: Optional[str] = None
    conversation_id: Optional[str] = None
    followup_draft_id: Optional[str] = None
    supporting_evidence: List[Dict[str, Any]] = Field(default_factory=list)
    guardrail_flags: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Tool 1: search_policy_documents
# ---------------------------------------------------------------------------
def search_policy_documents(
    query: str,
    top_k: int = 4,
    category: Optional[str] = None,
    vector_store: Optional[PolicyVectorStore] = None,
) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "search_policy_documents"
    try:
        params = SearchPolicyInput(query=query, top_k=top_k, category=category)
        store = vector_store or get_vector_store()
        hits = store.search(
            query=params.query,
            top_k=params.top_k,
            category=params.category if params.category in {"health", "term", "motor", "general"} else None,
        )
        warnings = []
        if not hits:
            warnings.append("No relevant policy passages met the minimum similarity threshold.")
        return _log_tool(
            ToolResult(
                tool_name=name,
                success=True,
                data={"passages": [h.to_dict() for h in hits], "total_found": len(hits), "backend": store.backend},
                warnings=warnings,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid input: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Vector search failed: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 2: get_product_details
# ---------------------------------------------------------------------------
def get_product_details(db: Session, product_id: str) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "get_product_details"
    try:
        params = GetProductInput(product_id=product_id)
        product = db.query(Product).filter(Product.id == params.product_id).first()
        if not product:
            return _log_tool(
                ToolResult(
                    name,
                    False,
                    error=f"Product '{params.product_id}' was not found in the synthetic catalog.",
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )
        data = _serialize_product(product)
        warnings = (
            [f"Missing structured fields: {', '.join(product.missing_fields)}"]
            if product.missing_fields
            else []
        )
        return _log_tool(
            ToolResult(name, True, data=data, warnings=warnings, latency_ms=(time.perf_counter() - start) * 1000)
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid input: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Database error: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 3: compare_insurance_products
# ---------------------------------------------------------------------------
def _serialize_product(p: Product) -> Dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "insurer_name": p.insurer_name,
        "category": p.category,
        "summary": p.summary,
        "sum_insured_options_inr": list(p.sum_insured_options_inr or []),
        "base_annual_premium_inr": p.base_annual_premium_inr,
        "premium_formula_description": p.premium_formula_description,
        "waiting_period_ped_months": p.waiting_period_ped_months,
        "waiting_period_initial_days": p.waiting_period_initial_days,
        "room_rent_limit": p.room_rent_limit,
        "copay_percent": p.copay_percent,
        "entry_age_min": p.entry_age_min,
        "entry_age_max": p.entry_age_max,
        "key_benefits": list(p.key_benefits or []),
        "key_exclusions": list(p.key_exclusions or []),
        "claim_process_summary": p.claim_process_summary,
        "riders_available": list(p.riders_available or []),
        "missing_fields": list(p.missing_fields or []),
        "source_document": p.source_document,
        "is_synthetic": p.is_synthetic,
    }


def _fmt(val: Any, suffix: str = "", prefix: str = "") -> str:
    if val is None or val == "" or val == []:
        return "Not specified (Missing in catalog)"
    if isinstance(val, list):
        return "; ".join(str(v) for v in val)
    return f"{prefix}{val}{suffix}"


def compare_insurance_products(db: Session, product_ids: List[str]) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "compare_insurance_products"
    try:
        unique_ids = list(dict.fromkeys(product_ids))
        params = CompareProductsInput(product_ids=unique_ids)
        products = db.query(Product).filter(Product.id.in_(params.product_ids)).all()
        prod_map = {p.id: p for p in products}
        missing_ids = [pid for pid in params.product_ids if pid not in prod_map]
        if len(products) < 2:
            return _log_tool(
                ToolResult(
                    name,
                    False,
                    error=f"At least 2 valid products required for comparison. Not found: {missing_ids}",
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )

        ordered = [prod_map[pid] for pid in params.product_ids if pid in prod_map]
        attributes = [
            ("Insurer (Synthetic)", lambda p: _fmt(p.insurer_name)),
            ("Category", lambda p: p.category.title()),
            (
                "Base Annual Premium (Demo Estimate)",
                lambda p: f"INR {p.base_annual_premium_inr:,.0f}" if p.base_annual_premium_inr is not None else "Not specified (Missing)",
            ),
            (
                "Sum Insured Options (INR)",
                lambda p: ", ".join(f"{v:,.0f}" for v in p.sum_insured_options_inr) if p.sum_insured_options_inr else "Not specified",
            ),
            (
                "PED Waiting Period",
                lambda p: _fmt(p.waiting_period_ped_months, suffix=" months"),
            ),
            (
                "Initial Waiting Period",
                lambda p: _fmt(p.waiting_period_initial_days, suffix=" days"),
            ),
            ("Room Rent Limit", lambda p: _fmt(p.room_rent_limit)),
            ("Co-pay %", lambda p: f"{p.copay_percent:.0f}%" if p.copay_percent is not None else "Not specified (Missing)"),
            (
                "Entry Age Range",
                lambda p: f"{p.entry_age_min}–{p.entry_age_max} years" if p.entry_age_min is not None and p.entry_age_max is not None else "Not specified",
            ),
            ("Key Benefits", lambda p: _fmt(p.key_benefits)),
            ("Key Exclusions", lambda p: _fmt(p.key_exclusions)),
            ("Optional Riders", lambda p: _fmt(p.riders_available)),
            ("Source Document", lambda p: _fmt(p.source_document)),
        ]

        table: List[Dict[str, Any]] = []
        differences: List[str] = []
        for label, getter in attributes:
            row: Dict[str, Any] = {"Attribute": label}
            values = set()
            for p in ordered:
                val = getter(p)
                row[p.name] = val
                values.add(val)
            table.append(row)
            if len(values) > 1 and label not in {"Insurer (Synthetic)", "Source Document"}:
                differences.append(f"{label}: " + " | ".join(f"{p.name}: {row[p.name]}" for p in ordered))

        missing_information: Dict[str, List[str]] = {
            p.name: list(p.missing_fields or []) for p in ordered if p.missing_fields
        }
        warnings = []
        if missing_ids:
            warnings.append(f"Skipped unknown product IDs: {', '.join(missing_ids)}")
        if missing_information:
            warnings.append("Some products have missing attributes explicitly flagged in the table.")

        return _log_tool(
            ToolResult(
                name,
                True,
                data={
                    "products": [_serialize_product(p) for p in ordered],
                    "comparison_table": table,
                    "differences": differences,
                    "missing_information": missing_information,
                    "notice": "All values come from the fictional demonstration catalog. Base premiums are illustrative starting estimates, not live insurer quotes.",
                },
                warnings=warnings,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid input: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Comparison failed: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 4: calculate_premium_estimate (explicit demonstration formulas)
# ---------------------------------------------------------------------------
def calculate_premium_estimate(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "calculate_premium_estimate"
    try:
        params = CalculatePremiumInput(**payload)
        product = db.query(Product).filter(Product.id == params.product_id).first()
        if not product:
            return _log_tool(
                ToolResult(name, False, error=f"Product '{params.product_id}' not found.", latency_ms=(time.perf_counter() - start) * 1000)
            )
        if product.base_annual_premium_inr is None:
            return _log_tool(
                ToolResult(
                    name,
                    False,
                    error=f"No base demonstration premium defined for '{product.name}'. Cannot estimate without fabricating data.",
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )

        tier_mult = {"tier1": 1.15, "tier2": 1.0, "tier3": 0.90}.get(params.city_tier.lower(), 1.0)
        assumptions = [
            "Synthetic demonstration formula — NOT an insurer quote or underwriting offer.",
            f"City tier '{params.city_tier}' multiplier: {tier_mult:.2f}x",
        ]

        if product.category == "health":
            base = product.base_annual_premium_inr
            si_factor = max(0.5, params.sum_insured_inr / 500_000.0)
            age_factor = 1.0 + max(0, params.age - 30) * 0.035
            family_factor = 1.0 + max(0, params.family_size - 1) * 0.45
            smoker_factor = 1.18 if params.smoker else 1.0
            annual = base * (si_factor ** 0.72) * age_factor * family_factor * smoker_factor * tier_mult
            formula = (
                "base * (sum_insured / 500000)^0.72 * (1 + max(0, age-30)*0.035) * "
                "(1 + max(0, family_size-1)*0.45) * smoker_factor * tier_mult"
            )
            assumptions.append(f"Age {params.age}, family size {params.family_size}, smoker={params.smoker}")
        elif product.category == "term":
            base = product.base_annual_premium_inr
            si_factor = params.sum_insured_inr / 10_000_000.0  # per 1 Crore baseline
            age_factor = 1.0 + max(0, params.age - 28) * 0.055
            smoker_factor = 1.55 if params.smoker else 1.0
            annual = base * si_factor * age_factor * smoker_factor * tier_mult
            formula = (
                "base * (sum_insured / 10000000) * (1 + max(0, age-28)*0.055) * "
                "smoker_factor(1.55 if smoker else 1.0) * tier_mult"
            )
            assumptions.append(f"Age {params.age}, non-medical flat demo table, smoker={params.smoker}")
        else:  # motor
            idv = params.vehicle_idv_inr or params.sum_insured_inr
            v_age = params.vehicle_age_years if params.vehicle_age_years is not None else 2
            age_dep = max(0.65, 1.0 - v_age * 0.06)
            tp_component = 3416.0  # Illustrative fixed synthetic TP base
            od_component = idv * 0.018 * age_dep * tier_mult
            annual = max(product.base_annual_premium_inr * 0.6, od_component + tp_component)
            formula = "max(base*0.6, (IDV * 0.018 * max(0.65, 1 - vehicle_age*0.06) * tier_mult) + 3416_demo_TP)"
            assumptions.append(f"IDV INR {idv:,.0f}, vehicle age {v_age} yrs, excludes GST & add-on riders")

        annual_rounded = round(annual, 0)
        return _log_tool(
            ToolResult(
                name,
                True,
                data={
                    "product_id": product.id,
                    "product_name": product.name,
                    "category": product.category,
                    "estimated_annual_premium_inr": annual_rounded,
                    "estimated_monthly_inr": round(annual_rounded / 12.0, 0),
                    "formula_used": formula,
                    "assumptions": assumptions,
                    "is_estimate_only": True,
                    "disclaimer": "DEMONSTRATION ESTIMATE ONLY: Actual premiums require insurer underwriting, applicable taxes, and policy endorsements.",
                },
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid premium inputs: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Premium calculation error: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 5: save_customer_profile
# ---------------------------------------------------------------------------
def save_customer_profile(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "save_customer_profile"
    try:
        params = SaveCustomerProfileInput(**payload)
        if not params.consent_granted:
            return _log_tool(
                ToolResult(
                    name,
                    True,
                    data={"saved": False, "reason": "Customer consent not granted; skipped persistent save."},
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )

        warnings: List[str] = []
        customer: Optional[Customer] = None
        if params.customer_id:
            customer = db.query(Customer).filter(Customer.id == params.customer_id).first()
            if not customer:
                return _log_tool(
                    ToolResult(name, False, error=f"Customer '{params.customer_id}' not found.", latency_ms=(time.perf_counter() - start) * 1000)
                )
        elif params.full_name:
            customer = Customer(full_name=redact_pii_text(params.full_name), is_synthetic=True)
            db.add(customer)
            db.flush()
        else:
            return _log_tool(
                ToolResult(name, False, error="Either customer_id or full_name is required.", latency_ms=(time.perf_counter() - start) * 1000)
            )

        if not customer.consent_to_store_memory:
            return _log_tool(
                ToolResult(
                    name,
                    True,
                    data={"saved": False, "customer_id": customer.id, "reason": "Customer opted out of memory storage."},
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )

        updated_fields: List[str] = []
        for field_name in [
            "age",
            "city",
            "preferred_category",
            "annual_budget_inr",
            "desired_coverage_inr",
            "family_size",
        ]:
            val = getattr(params, field_name)
            if val is not None:
                setattr(customer, field_name, val)
                updated_fields.append(field_name)

        if params.existing_policies:
            existing = list(customer.existing_policies or [])
            customer.existing_policies = list(dict.fromkeys([*existing, *params.existing_policies]))
            updated_fields.append("existing_policies")

        db.commit()
        db.refresh(customer)

        mem_mgr = MemoryManager(db)
        saved_memory_keys: List[str] = []
        for k, v in params.memory_updates.items():
            item, err = mem_mgr.upsert_memory_item(
                customer_id=customer.id,
                memory_key=k,
                memory_value=str(v),
                source=params.source,
                customer_approved=True,
                actor="save_customer_profile_tool",
            )
            if item:
                saved_memory_keys.append(k)
            elif err:
                warnings.append(f"Memory '{k}' skipped: {err}")

        return _log_tool(
            ToolResult(
                name,
                True,
                data={
                    "saved": True,
                    "customer_id": customer.id,
                    "updated_fields": updated_fields,
                    "saved_memory_keys": saved_memory_keys,
                },
                warnings=warnings,
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid profile data: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        db.rollback()
        return _log_tool(
            ToolResult(name, False, error=f"Failed to save profile: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 6: retrieve_customer_profile
# ---------------------------------------------------------------------------
def retrieve_customer_profile(db: Session, customer_id: str) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "retrieve_customer_profile"
    try:
        params = RetrieveCustomerInput(customer_id=customer_id)
        mem_mgr = MemoryManager(db)
        data = mem_mgr.get_customer_memory(params.customer_id)
        if not data:
            return _log_tool(
                ToolResult(
                    name,
                    False,
                    error=f"Customer '{params.customer_id}' not found.",
                    latency_ms=(time.perf_counter() - start) * 1000,
                )
            )
        return _log_tool(
            ToolResult(name, True, data=data, latency_ms=(time.perf_counter() - start) * 1000)
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid input: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Failed to retrieve profile: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 7: create_followup_draft
# ---------------------------------------------------------------------------
def create_followup_draft(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "create_followup_draft"
    try:
        params = CreateFollowUpDraftInput(**payload)
        safe_body = redact_pii_text(params.body)
        draft = FollowUpDraft(
            customer_id=params.customer_id or None,
            conversation_id=params.conversation_id or None,
            subject=redact_pii_text(params.subject),
            body=safe_body,
            channel=params.channel if params.channel in {"email", "whatsapp", "call_script"} else "email",
            objections_addressed=params.objections_addressed,
            next_steps=params.next_steps,
            status="draft_pending_approval",
            sent_externally=False,
        )
        db.add(draft)
        db.flush()
        db.add(
            AuditLog(
                actor="sales_assistance_agent",
                action="followup_draft_created",
                entity_type="followup_draft",
                entity_id=draft.id,
                details={"channel": draft.channel, "sent_externally": False},
            )
        )
        db.commit()
        db.refresh(draft)
        return _log_tool(
            ToolResult(
                name,
                True,
                data={
                    "draft_id": draft.id,
                    "subject": draft.subject,
                    "channel": draft.channel,
                    "status": draft.status,
                    "sent_externally": False,
                },
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid draft data: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        db.rollback()
        return _log_tool(
            ToolResult(name, False, error=f"Failed to create draft: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )


# ---------------------------------------------------------------------------
# Tool 8: create_human_review_request
# ---------------------------------------------------------------------------
def create_human_review_request(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    name = "create_human_review_request"
    try:
        params = CreateHumanReviewInput(**payload)
        req = ApprovalRequest(
            request_type=params.request_type,
            priority=params.priority if params.priority in {"low", "medium", "high"} else "medium",
            status="pending",
            title=redact_pii_text(params.title),
            customer_id=params.customer_id or None,
            conversation_id=params.conversation_id or None,
            followup_draft_id=params.followup_draft_id or None,
            draft_content=redact_pii_text(params.draft_content),
            agent_reasoning_summary=redact_pii_text(params.agent_reasoning_summary),
            supporting_evidence=params.supporting_evidence,
            guardrail_flags=params.guardrail_flags,
        )
        db.add(req)
        db.flush()
        db.add(
            AuditLog(
                actor="supervisor_agent",
                action="human_review_requested",
                entity_type="approval_request",
                entity_id=req.id,
                details={"request_type": req.request_type, "priority": req.priority},
            )
        )
        db.commit()
        db.refresh(req)
        return _log_tool(
            ToolResult(
                name,
                True,
                data={
                    "approval_request_id": req.id,
                    "request_type": req.request_type,
                    "priority": req.priority,
                    "status": req.status,
                },
                latency_ms=(time.perf_counter() - start) * 1000,
            )
        )
    except ValidationError as exc:
        return _log_tool(
            ToolResult(name, False, error=f"Invalid approval request: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
    except Exception as exc:
        db.rollback()
        return _log_tool(
            ToolResult(name, False, error=f"Failed to create approval request: {exc}", latency_ms=(time.perf_counter() - start) * 1000)
        )
