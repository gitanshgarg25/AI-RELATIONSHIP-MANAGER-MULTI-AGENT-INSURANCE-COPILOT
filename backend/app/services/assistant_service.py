"""Single AI Insurance Assistant replacing the previous 6-agent LangGraph system.

Execution flow (easy to read and debug):
1. Validate user input (`validate_user_message`).
2. Load session history & saved customer details from SQLite.
3. Extract simple structured details (category, age, budget, coverage, family size, city).
4. Decide which task to perform and directly call the relevant Python tool(s):
   - Policy question      -> search_policy_documents()
   - Product comparison   -> compare_products() (and search_policy_documents() if clauses asked)
   - Product details      -> get_product_details()
   - Follow-up draft      -> create_followup_draft() (queued for human review, never auto-sent)
   - Missing details      -> ask clearly instead of assuming
5. If an LLM API key is configured, generate a grounded answer using retrieved context.
   Otherwise, return a clearly labelled Demonstration Mode response from the real retrieved data.
6. Run a basic check (`check_document_support`) to flag unsupported answers.
"""

import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.guardrails.checks import (
    check_document_support,
    redact_sensitive_text,
    validate_user_message,
)
from app.memory.memory_manager import MemoryManager
from app.models.entities import Product
from app.rag.embeddings import tokenize_insurance_text
from app.rag.vector_store import PolicyVectorStore
from app.services.llm_provider import LLMService
from app.tools.insurance_tools import (
    compare_products,
    create_followup_draft,
    get_product_details,
    save_customer_details,
    search_policy_documents,
)

# One clearly defined system prompt for the entire assistant
SYSTEM_PROMPT = """You are a helpful AI Insurance Relationship Manager Assistant.

Rules:
1. Answer policy questions strictly using the provided document excerpts. Include source filenames and page numbers.
2. Never invent premiums, waiting periods, exclusions, or guarantees. If information is missing from the documents or catalog, say so clearly.
3. All sample products and policy brochures in this demo are fictional. Always remind users that quotes and coverage require official insurer underwriting.
4. Do not assume missing customer details (age, budget, coverage, family size). Ask for them politely.
5. Never auto-send customer messages; follow-up drafts require human approval first.
"""

_CATEGORY_WORDS = {
    "health": ["health", "medical", "mediclaim", "hospital", "maternity", "ped", "room rent", "pre-existing", "floater"],
    "term": ["term", "life insurance", "death benefit", "suicide", "nominee", "life cover", "sum assured"],
    "motor": ["motor", "car", "vehicle", "auto", "idv", "ncb", "zero dep", "depreciation", "garage", "third party"],
}

_PRODUCT_ALIASES = {
    "health_shield_plus": ["shield plus", "health shield"],
    "health_care_essential": ["care essential", "essential health"],
    "health_family_prime": ["family prime"],
    "term_pure_protect": ["pure protect", "pure term"],
    "term_income_guard": ["income guard"],
    "motor_drive_comprehensive": ["drive comprehensive", "comprehensive motor"],
    "motor_zero_dep_elite": ["zero dep elite", "zero-dep elite"],
}

_CITIES = [
    "delhi", "mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "chennai",
    "kolkata", "gurgaon", "gurugram", "noida", "ahmedabad", "jaipur",
]

_UNSUPPORTED_TOPICS = [
    "pet insurance", "dog insurance", "cat insurance", "spaceship", "mars",
    "crypto insurance", "wedding insurance", "hair transplant", "cosmetic veneer",
]


def _extract_amount(text: str, pattern: str) -> Optional[float]:
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    raw = match.group(1).replace(",", "")
    unit = (match.group(2) or "").lower()
    try:
        value = float(raw)
    except ValueError:
        return None
    if "crore" in unit or unit == "cr":
        return value * 10_000_000
    if "lakh" in unit or unit == "lac":
        return value * 100_000
    if unit == "k":
        return value * 1_000
    return value


def extract_customer_details(message: str) -> Dict[str, Any]:
    """Pull obvious, explicitly supplied fields from the user's message."""
    lower = message.lower()
    details: Dict[str, Any] = {}

    # Word-boundary match prevents 'car' matching inside 'care'
    scores = {
        cat: sum(1 for w in words if re.search(rf"\b{re.escape(w)}\b", lower))
        for cat, words in _CATEGORY_WORDS.items()
    }
    best_cat = max(scores, key=lambda c: scores[c])
    if scores[best_cat] > 0:
        details["category"] = best_cat

    products = [
        pid for pid, aliases in _PRODUCT_ALIASES.items() if any(a in lower for a in aliases)
    ]
    if products:
        details["mentioned_products"] = products
        if "category" not in details:
            prefix = products[0].split("_")[0]
            if prefix in {"health", "term", "motor"}:
                details["category"] = prefix

    age_m = re.search(r"\b(?:i am|i'm|age(?:\s+is)?|aged)\s*(\d{2})\b|\b(\d{2})\s*(?:years?|yrs?)\s*old\b", lower)
    if age_m:
        age = int(age_m.group(1) or age_m.group(2))
        if 18 <= age <= 99:
            details["age"] = age

    fam_m = re.search(r"\bfamily\s+of\s+(\d{1,2})\b|\b(\d{1,2})\s+members?\b", lower)
    if fam_m:
        details["family_size"] = int(fam_m.group(1) or fam_m.group(2))

    for city in _CITIES:
        if re.search(rf"\b{city}\b", lower):
            details["city"] = "Bengaluru" if city == "bangalore" else city.title()
            break

    budget = _extract_amount(
        message,
        r"budget(?:\s+is|\s+of|\s+under|\s+around)?\s*(?:inr|rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|crore|cr)?",
    )
    if budget and 1_000 <= budget <= 5_000_000:
        details["annual_budget_inr"] = budget

    coverage = _extract_amount(
        message,
        r"(?:cover|coverage|sum\s+insured|sum\s+assured)(?:\s+of|\s+is)?\s*(?:inr|rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|crore|crores|cr)?",
    )
    if coverage is None:
        coverage = _extract_amount(
            message,
            r"\b([\d,]+(?:\.\d+)?)\s*(lakh|lakhs|lac|crore|crores|cr)\b",
        )
    if coverage and coverage >= 50_000:
        details["desired_coverage_inr"] = coverage

    return details


def decide_intent(message: str, ctx: Dict[str, Any]) -> str:
    """Straightforward rule-based intent classification."""
    lower = message.lower()

    if any(topic in lower for topic in _UNSUPPORTED_TOPICS):
        return "unsupported_question"

    if any(p in lower for p in ["draft email", "draft a follow", "follow-up", "follow up", "whatsapp draft", "draft message"]):
        return "followup_draft"

    has_compare = any(p in lower for p in ["compare", " vs ", "versus", "side by side", "difference between"])
    if has_compare and "cashless" not in lower:
        return "product_comparison"

    if any(p in lower for p in ["details of", "tell me about", "overview of"]) and ctx.get("mentioned_products"):
        return "product_details"

    if any(p in lower for p in ["recommend", "suggest", "best plan", "best policy", "which plan", "need insurance"]):
        return "recommendation"

    return "policy_question"


def _find_missing_details(intent: str, ctx: Dict[str, Any]) -> List[str]:
    if intent != "recommendation":
        return []
    missing = []
    if not ctx.get("category"):
        missing.append("Insurance category (health, term, or motor)")
    if not ctx.get("age") and ctx.get("category") in {"health", "term", None}:
        missing.append("Age")
    if not ctx.get("annual_budget_inr"):
        missing.append("Approximate annual budget (INR)")
    if not ctx.get("desired_coverage_inr"):
        missing.append("Desired coverage amount (INR)")
    return missing


def _best_sentences(text: str, query: str, max_chars: int = 580) -> str:
    """Return the sentences inside a chunk that best match the user's question."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= max_chars:
        return normalized
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    q_tokens = set(tokenize_insurance_text(query, expand_synonyms=True))
    scored = [
        (len(q_tokens & set(tokenize_insurance_text(s, expand_synonyms=True))), -i, i, s)
        for i, s in enumerate(sentences)
    ]
    scored.sort(reverse=True)
    picked, length = [], 0
    for _score, _ni, idx, sent in scored:
        if length + len(sent) > max_chars and picked:
            continue
        picked.append(idx)
        length += len(sent) + 1
        if length >= max_chars:
            break
    picked.sort()
    return " ".join(sentences[i] for i in picked)


def _select_product_ids(db: Session, ctx: Dict[str, Any], limit: int = 3) -> List[str]:
    mentioned = ctx.get("mentioned_products") or []
    if len(mentioned) >= 2:
        return mentioned[:limit]
    query = db.query(Product)
    if ctx.get("category") in {"health", "term", "motor"}:
        query = query.filter(Product.category == ctx["category"])
    ids = [p.id for p in query.order_by(Product.id.asc()).limit(limit).all()]
    if mentioned and mentioned[0] not in ids:
        ids = [mentioned[0], *ids][:limit]
    return ids


def ask_insurance_assistant(
    db: Session,
    message: str,
    conversation_id: str = "",
    customer_id: Optional[str] = None,
    vector_store: Optional[PolicyVectorStore] = None,
    llm_service: Optional[LLMService] = None,
    force_tool_failure: bool = False,
) -> Dict[str, Any]:
    """Main entrypoint for the single AI Insurance Assistant."""
    llm = llm_service or LLMService()
    mem = MemoryManager(db)
    tools_used: List[Dict[str, Any]] = []
    citations: List[Dict[str, Any]] = []
    comparison_table: List[Dict[str, Any]] = []
    followup_draft: Optional[Dict[str, Any]] = None
    mode = "demonstration" if llm.is_demo_mode else f"live_llm:{llm.provider}"

    # 1. Basic input validation
    validation = validate_user_message(message)
    if not validation.valid:
        return {
            "response": validation.blocked_reason,
            "intent": validation.flags[0] if validation.flags else "invalid_input",
            "mode": mode,
            "llm_provider": llm.provider,
            "extracted_context": {},
            "missing_information": [],
            "citations": [],
            "tools_used": [],
            "comparison_table": [],
            "followup_draft": None,
            "warnings": validation.warnings,
            "support_check": {"supported": False, "citations_found": 0, "flags": validation.flags},
            "requires_review": False,
        }

    safe_message = redact_sensitive_text(message)

    # 2. Load session history + saved customer record from SQLite
    history = mem.get_recent_messages(conversation_id, limit=8) if conversation_id else []
    ctx = mem.get_session_context(conversation_id) if conversation_id else {}
    customer_name = "Customer"
    if customer_id:
        saved_cust = mem.get_customer_summary(customer_id)
        if saved_cust:
            customer_name = saved_cust.get("full_name") or "Customer"
            for src_key, dst_key in [
                ("preferred_category", "category"),
                ("age", "age"),
                ("city", "city"),
                ("annual_budget_inr", "annual_budget_inr"),
                ("desired_coverage_inr", "desired_coverage_inr"),
                ("family_size", "family_size"),
            ]:
                if ctx.get(dst_key) is None and saved_cust.get(src_key) is not None:
                    ctx[dst_key] = saved_cust[src_key]

    # 3. Extract new details supplied in this message & optionally save to SQLite
    new_details = extract_customer_details(safe_message)
    ctx.update({k: v for k, v in new_details.items() if v is not None})
    if conversation_id:
        mem.save_session_context(conversation_id, ctx)

    save_fields = {
        k: new_details[k]
        for k in ["age", "city", "annual_budget_inr", "desired_coverage_inr", "family_size"]
        if k in new_details
    }
    if "category" in new_details:
        save_fields["preferred_category"] = new_details["category"]
    if customer_id and save_fields:
        tools_used.append(save_customer_details(db, {"customer_id": customer_id, **save_fields}))

    # 4. Decide intent and call the right tool(s)
    intent = decide_intent(safe_message, ctx)
    missing_info = _find_missing_details(intent, ctx)
    response_parts: List[str] = []
    requires_review = False
    warnings = list(validation.warnings)

    # Optional simulated failure for evaluation tests
    if force_tool_failure:
        tools_used.append(
            {
                "tool_name": "search_policy_documents",
                "success": False,
                "data": None,
                "error": "Simulated document search failure.",
                "warnings": [],
                "latency_ms": 0.1,
            }
        )
        return {
            "response": (
                "I could not search the policy documents because of a tool error. "
                "To avoid inventing policy details, please retry or check the Policy Document Library."
            ),
            "intent": intent,
            "mode": mode,
            "llm_provider": llm.provider,
            "extracted_context": ctx,
            "missing_information": missing_info,
            "citations": [],
            "tools_used": tools_used,
            "comparison_table": [],
            "followup_draft": None,
            "warnings": [*warnings, "Tool execution error occurred."],
            "support_check": {"supported": False, "citations_found": 0, "flags": ["tool_failure"]},
            "requires_review": True,
        }

    # --- Task A: Policy Document Q&A (RAG) ---
    if intent in {"policy_question", "unsupported_question", "recommendation"}:
        search_cat = None if intent == "unsupported_question" else ctx.get("category")
        search_res = search_policy_documents(
            query=safe_message, top_k=4, category=search_cat, vector_store=vector_store
        )
        tools_used.append(search_res)
        passages = search_res.get("data", {}).get("passages", []) if search_res.get("success") else []
        if intent == "unsupported_question":
            passages = []
        citations = passages

        if not passages:
            requires_review = True
            response_parts.append(
                "I could not find supporting information for this question in the uploaded policy documents. "
                "I will not invent policy details — please upload the relevant policy PDF or check with a relationship manager."
            )
        else:
            context_block = "\n\n".join(
                f"[{p['document_name']}, p.{p['page']}, {p['section']}]\n{p['passage']}" for p in passages
            )
            history_text = "\n".join(f"{h['role']}: {h['content']}" for h in history[-4:])
            llm_reply, llm_mode = llm.generate(
                system_instructions=SYSTEM_PROMPT,
                user_prompt=f"Recent history:\n{history_text}\n\nQuestion: {safe_message}",
                untrusted_context=context_block,
            )
            if llm_reply:
                mode = llm_mode
                response_parts.append(llm_reply)
            else:
                if llm_mode == "demonstration_fallback":
                    mode = llm_mode
                    warnings.append("Live LLM call failed; fell back to deterministic Demonstration Mode.")
                bullets = [
                    f"- **{p['title']}** (`{p['document_name']}`, p.{p['page']}, *{p['section']}*): "
                    f"{_best_sentences(p['passage'], safe_message)}"
                    for p in passages[:3]
                ]
                response_parts.append(
                    "Based on the indexed fictional policy documents:\n\n"
                    + "\n".join(bullets)
                    + "\n\n*Demo note: Always verify exact wording in the official policy brochure before advising a customer.*"
                )

    # --- Task B: Product Details ---
    if intent == "product_details" and ctx.get("mentioned_products"):
        det = get_product_details(db, ctx["mentioned_products"][0])
        tools_used.append(det)
        if det.get("success"):
            p = det["data"]
            premium_str = f"INR {p['base_annual_premium_inr']:,.0f}/yr (demo)" if p["base_annual_premium_inr"] else "Not specified"
            response_parts.append(
                f"**{p['name']}** ({p['insurer_name']})\n"
                f"- Summary: {p['summary']}\n"
                f"- Base Premium: {premium_str}\n"
                f"- Key Benefits: {', '.join(p['key_benefits']) or 'Not specified'}\n"
                f"- Key Exclusions: {', '.join(p['key_exclusions']) or 'Not specified'}"
            )
        else:
            response_parts.append(f"Could not load product details: {det.get('error')}")

    # --- Task C: Product Comparison ---
    if intent in {"product_comparison", "recommendation"}:
        product_ids = _select_product_ids(db, ctx, limit=3)
        if len(product_ids) >= 2:
            cmp_res = compare_products(db, product_ids)
            tools_used.append(cmp_res)
            if cmp_res.get("success"):
                data = cmp_res["data"]
                comparison_table = data["comparison_table"]
                names = ", ".join(p["name"] for p in data["products"])
                lines = [f"**Product Comparison (Fictional Demo Catalog):** {names}"]
                for diff in data["differences"][:5]:
                    lines.append(f"- {diff}")
                if data["missing_information"]:
                    lines.append(
                        "Missing catalog fields (not invented): "
                        + "; ".join(f"{k}: {', '.join(v)}" for k, v in data["missing_information"].items())
                    )
                response_parts.append("\n".join(lines))
            else:
                warnings.append(str(cmp_res.get("error")))

    # Ask politely for missing customer info instead of assuming
    if missing_info:
        requires_review = True
        response_parts.append(
            "**Missing Details Needed Before Recommending:**\n"
            + "\n".join(f"- {item}" for item in missing_info)
        )

    # --- Task D: Follow-up Draft (requires human approval) ---
    if intent == "followup_draft":
        cat_label = (ctx.get("category") or "insurance").title()
        channel = "whatsapp" if "whatsapp" in safe_message.lower() else "email"
        subject = f"Follow-up: Your {cat_label} Insurance Discussion"
        body = (
            f"Hello {customer_name},\n\n"
            f"Thank you for speaking with us about {cat_label.lower()} insurance. "
            "Based on our conversation, I have prepared fictional demo options for you to review. "
            "All premiums and policy terms are illustrative and subject to official insurer underwriting.\n\n"
            "Would you be available for a short call this week to confirm your requirements?\n\n"
            "Warm regards,\nRelationship Manager (Draft — Pending Human Approval)"
        )
        draft_res = create_followup_draft(
            db,
            {
                "customer_id": customer_id,
                "conversation_id": conversation_id or None,
                "subject": subject,
                "body": body,
                "channel": channel,
                "next_steps": [
                    "Review draft wording and product details",
                    "Approve, edit, or reject in the Follow-up Drafts page (never auto-sent)",
                ],
            },
        )
        tools_used.append(draft_res)
        if draft_res.get("success"):
            followup_draft = {**draft_res["data"], "body": body}
            requires_review = True
            response_parts.append(
                f"**Follow-up Draft Saved (Pending Human Approval — Not Sent):**\n"
                f"- Subject: *{subject}* (`{channel}`)\n"
                "- Open the **Follow-up Drafts** page to edit, approve, or reject it."
            )

    final_text = "\n\n".join(response_parts) or (
        "I could not find enough information to answer that. Please rephrase or ask about health, term, or motor policies."
    )
    support_check = check_document_support(citations, final_text)

    return {
        "response": final_text,
        "intent": intent,
        "mode": mode,
        "llm_provider": llm.provider,
        "extracted_context": ctx,
        "missing_information": missing_info,
        "citations": citations,
        "tools_used": tools_used,
        "comparison_table": comparison_table,
        "followup_draft": followup_draft,
        "warnings": warnings,
        "support_check": support_check,
        "requires_review": requires_review,
    }
