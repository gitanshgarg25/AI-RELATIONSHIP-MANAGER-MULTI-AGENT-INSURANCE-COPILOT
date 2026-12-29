"""Five simple, validated Python tools used by the AI Insurance Assistant.

Tools:
1. search_policy_documents() — semantic search over uploaded PDF/TXT policy docs (ChromaDB)
2. compare_products()        — side-by-side comparison of stored SQLite product records
3. get_product_details()     — fetch one product record from SQLite
4. save_customer_details()   — save/update customer fields in SQLite
5. create_followup_draft()   — save a follow-up draft (never auto-sent externally)
"""

import time
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.config.logging_config import get_logger
from app.guardrails.checks import redact_sensitive_text
from app.models.entities import ApprovalRequest, Customer, FollowUpDraft, Product
from app.rag.vector_store import PolicyVectorStore, get_vector_store

logger = get_logger(__name__)


def _result(
    tool_name: str,
    success: bool,
    start: float,
    data: Any = None,
    error: Optional[str] = None,
    warnings: Optional[List[str]] = None,
) -> Dict[str, Any]:
    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        f"Tool {tool_name} -> success={success}",
        extra={"extra_fields": {"tool": tool_name, "success": success, "latency_ms": latency_ms}},
    )
    return {
        "tool_name": tool_name,
        "success": success,
        "data": data,
        "error": error,
        "warnings": warnings or [],
        "latency_ms": latency_ms,
    }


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


def _fmt(val: Any, suffix: str = "") -> str:
    if val is None or val == "" or val == []:
        return "Not specified"
    if isinstance(val, list):
        return "; ".join(str(v) for v in val)
    return f"{val}{suffix}"


# ---------------------------------------------------------------------------
# Tool 1: search_policy_documents
# ---------------------------------------------------------------------------
class _SearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=10)
    category: Optional[str] = None


def search_policy_documents(
    query: str,
    top_k: int = 4,
    category: Optional[str] = None,
    vector_store: Optional[PolicyVectorStore] = None,
) -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        params = _SearchInput(query=query, top_k=top_k, category=category)
        store = vector_store or get_vector_store()
        valid_cat = params.category if params.category in {"health", "term", "motor", "general"} else None
        hits = store.search(query=params.query, top_k=params.top_k, category=valid_cat)
        warnings = [] if hits else ["No matching policy document passages found."]
        return _result(
            "search_policy_documents",
            True,
            start,
            data={"passages": [h.to_dict() for h in hits], "total_found": len(hits)},
            warnings=warnings,
        )
    except ValidationError as exc:
        return _result("search_policy_documents", False, start, error=f"Invalid input: {exc}")
    except Exception as exc:
        return _result("search_policy_documents", False, start, error=f"Search failed: {exc}")


# ---------------------------------------------------------------------------
# Tool 2: get_product_details
# ---------------------------------------------------------------------------
def get_product_details(db: Session, product_id: str) -> Dict[str, Any]:
    start = time.perf_counter()
    if not product_id or len(product_id.strip()) < 2:
        return _result("get_product_details", False, start, error="Invalid product_id.")
    try:
        product = db.query(Product).filter(Product.id == product_id.strip()).first()
        if not product:
            return _result(
                "get_product_details", False, start, error=f"Product '{product_id}' not found."
            )
        warnings = (
            [f"Missing fields in catalog: {', '.join(product.missing_fields)}"]
            if product.missing_fields
            else []
        )
        return _result("get_product_details", True, start, data=_serialize_product(product), warnings=warnings)
    except Exception as exc:
        return _result("get_product_details", False, start, error=f"Database error: {exc}")


# ---------------------------------------------------------------------------
# Tool 3: compare_products
# ---------------------------------------------------------------------------
class _CompareInput(BaseModel):
    product_ids: List[str] = Field(min_length=2, max_length=5)


def compare_products(db: Session, product_ids: List[str]) -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        unique_ids = list(dict.fromkeys(product_ids))
        params = _CompareInput(product_ids=unique_ids)
        rows = db.query(Product).filter(Product.id.in_(params.product_ids)).all()
        prod_map = {p.id: p for p in rows}
        ordered = [prod_map[pid] for pid in params.product_ids if pid in prod_map]
        if len(ordered) < 2:
            return _result(
                "compare_products",
                False,
                start,
                error="At least 2 valid products are required for comparison.",
            )

        attributes = [
            ("Insurer (Fictional Demo)", lambda p: _fmt(p.insurer_name)),
            ("Category", lambda p: p.category.title()),
            (
                "Base Annual Premium (Demo)",
                lambda p: f"INR {p.base_annual_premium_inr:,.0f}" if p.base_annual_premium_inr is not None else "Not specified",
            ),
            (
                "Sum Insured Options (INR)",
                lambda p: ", ".join(f"{v:,.0f}" for v in p.sum_insured_options_inr) if p.sum_insured_options_inr else "Not specified",
            ),
            ("PED Waiting Period", lambda p: _fmt(p.waiting_period_ped_months, " months")),
            ("Initial Waiting Period", lambda p: _fmt(p.waiting_period_initial_days, " days")),
            ("Room Rent Limit", lambda p: _fmt(p.room_rent_limit)),
            ("Co-pay %", lambda p: f"{p.copay_percent:.0f}%" if p.copay_percent is not None else "Not specified"),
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
            if len(values) > 1 and label not in {"Insurer (Fictional Demo)", "Source Document"}:
                differences.append(f"{label}: " + " | ".join(f"{p.name}: {row[p.name]}" for p in ordered))

        missing_information = {
            p.name: list(p.missing_fields or []) for p in ordered if p.missing_fields
        }
        return _result(
            "compare_products",
            True,
            start,
            data={
                "products": [_serialize_product(p) for p in ordered],
                "comparison_table": table,
                "differences": differences,
                "missing_information": missing_information,
                "notice": "All values come from fictional demonstration product records, not live insurer quotes.",
            },
        )
    except ValidationError as exc:
        return _result("compare_products", False, start, error=f"Invalid input: {exc}")
    except Exception as exc:
        return _result("compare_products", False, start, error=f"Comparison failed: {exc}")


# ---------------------------------------------------------------------------
# Tool 4: save_customer_details
# ---------------------------------------------------------------------------
class _SaveCustomerInput(BaseModel):
    customer_id: Optional[str] = None
    full_name: Optional[str] = Field(default=None, max_length=160)
    age: Optional[int] = Field(default=None, ge=18, le=100)
    city: Optional[str] = Field(default=None, max_length=100)
    preferred_category: Optional[str] = None
    annual_budget_inr: Optional[float] = Field(default=None, gt=0)
    desired_coverage_inr: Optional[float] = Field(default=None, gt=0)
    family_size: Optional[int] = Field(default=None, ge=1, le=15)
    notes: Optional[str] = Field(default=None, max_length=1000)


def save_customer_details(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        params = _SaveCustomerInput(**payload)
        if params.customer_id:
            customer = db.query(Customer).filter(Customer.id == params.customer_id).first()
            if not customer:
                return _result(
                    "save_customer_details",
                    False,
                    start,
                    error=f"Customer '{params.customer_id}' not found.",
                )
        elif params.full_name:
            customer = Customer(full_name=redact_sensitive_text(params.full_name), is_synthetic=True)
            db.add(customer)
            db.flush()
        else:
            return _result(
                "save_customer_details",
                False,
                start,
                error="Provide either customer_id or full_name.",
            )

        updated_fields: List[str] = []
        for field in [
            "age",
            "city",
            "preferred_category",
            "annual_budget_inr",
            "desired_coverage_inr",
            "family_size",
            "notes",
        ]:
            val = getattr(params, field)
            if val is not None:
                setattr(customer, field, redact_sensitive_text(val) if isinstance(val, str) else val)
                updated_fields.append(field)

        db.commit()
        db.refresh(customer)
        return _result(
            "save_customer_details",
            True,
            start,
            data={"customer_id": customer.id, "updated_fields": updated_fields},
        )
    except ValidationError as exc:
        return _result("save_customer_details", False, start, error=f"Invalid customer data: {exc}")
    except Exception as exc:
        db.rollback()
        return _result("save_customer_details", False, start, error=f"Save failed: {exc}")


# ---------------------------------------------------------------------------
# Tool 5: create_followup_draft (also adds to review queue; never auto-sends)
# ---------------------------------------------------------------------------
class _FollowUpDraftInput(BaseModel):
    customer_id: Optional[str] = None
    conversation_id: Optional[str] = None
    subject: str = Field(min_length=3, max_length=220)
    body: str = Field(min_length=10, max_length=8000)
    channel: str = Field(default="email")
    next_steps: List[str] = Field(default_factory=list)


def create_followup_draft(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        params = _FollowUpDraftInput(**payload)
        safe_subject = redact_sensitive_text(params.subject)
        safe_body = redact_sensitive_text(params.body)
        channel = params.channel if params.channel in {"email", "whatsapp", "call_script"} else "email"

        draft = FollowUpDraft(
            customer_id=params.customer_id or None,
            conversation_id=params.conversation_id or None,
            subject=safe_subject,
            body=safe_body,
            channel=channel,
            next_steps=params.next_steps,
            status="draft_pending_approval",
            sent_externally=False,
        )
        db.add(draft)
        db.flush()

        # Keep existing review queue table synchronized so approvals UI works seamlessly
        review = ApprovalRequest(
            request_type="followup_draft",
            priority="medium",
            status="pending",
            title=safe_subject,
            customer_id=params.customer_id or None,
            conversation_id=params.conversation_id or None,
            followup_draft_id=draft.id,
            draft_content=safe_body,
            agent_reasoning_summary="Follow-up draft generated for human review before sending.",
            guardrail_flags=["draft_requires_human_approval"],
        )
        db.add(review)
        db.commit()
        db.refresh(draft)
        db.refresh(review)

        return _result(
            "create_followup_draft",
            True,
            start,
            data={
                "draft_id": draft.id,
                "approval_request_id": review.id,
                "subject": draft.subject,
                "channel": draft.channel,
                "status": draft.status,
                "sent_externally": False,
            },
        )
    except ValidationError as exc:
        return _result("create_followup_draft", False, start, error=f"Invalid draft data: {exc}")
    except Exception as exc:
        db.rollback()
        return _result("create_followup_draft", False, start, error=f"Draft save failed: {exc}")
