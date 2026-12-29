"""Agent 1: Customer Understanding Agent.

Extracts structured customer requirements, identifies intent and missing information,
updates session context, and persists consented non-sensitive profile updates.
Never assumes missing customer information.
"""

import re
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.agents.state import CopilotState
from app.tools.insurance_tools import save_customer_profile

_CATEGORY_KEYWORDS = {
    "health": ["health", "medical", "mediclaim", "hospital", "family floater", "maternity", "ped", "room rent", "pre-existing"],
    "term": ["term", "life insurance", "death benefit", "sum assured", "suicide", "nominee", "life cover"],
    "motor": ["motor", "car", "vehicle", "auto", "bike", "idv", "ncb", "zero dep", "depreciation", "bumper", "third party", "third-party", "garage"],
}

_UNSUPPORTED_DOMAINS = [
    "pet insurance", "dog insurance", "cat insurance", "spaceship", "mars",
    "crypto insurance", "wedding insurance", "travel insurance to antarctica",
    "cosmetic surgery", "dental veneer", "hair transplant", "lottery",
]

_KNOWN_CITIES = [
    "delhi", "mumbai", "bengaluru", "bangalore", "hyderabad", "pune", "chennai",
    "kolkata", "gurgaon", "gurugram", "noida", "ahmedabad", "jaipur", "chandigarh", "lucknow",
]


def _extract_amount_inr(text: str, patterns: List[str]) -> float | None:
    for pat in patterns:
        match = re.search(pat, text, re.I)
        if not match:
            continue
        raw_num = match.group(1).replace(",", "")
        unit = (match.group(2) or "").lower()
        try:
            value = float(raw_num)
        except ValueError:
            continue
        if "crore" in unit or unit == "cr":
            return value * 10_000_000
        if "lakh" in unit or unit == "lac":
            return value * 100_000
        if "k" == unit:
            return value * 1_000
        return value
    return None


def _extract_entities(message: str) -> Dict[str, Any]:
    lower = message.lower()
    extracted: Dict[str, Any] = {}

    # Category detection using word boundaries (prevents 'car' matching 'care', etc.)
    scores = {
        cat: sum(1 for kw in kws if re.search(rf"\b{re.escape(kw)}\b", lower))
        for cat, kws in _CATEGORY_KEYWORDS.items()
    }
    matched_cats = [c for c, s in scores.items() if s > 0]
    if len(matched_cats) == 1:
        extracted["category"] = matched_cats[0]
    elif len(matched_cats) > 1:
        best = max(scores, key=lambda c: scores[c])
        extracted["category"] = best

    # Age (only when voluntarily supplied clearly)
    age_match = re.search(r"\b(?:i am|i'm|age(?:\s+is)?|aged)\s*(\d{2})\b|\b(\d{2})\s*(?:years?\s*old|yrs?\s*old|y/o)\b", lower)
    if age_match:
        age_val = int(age_match.group(1) or age_match.group(2))
        if 18 <= age_val <= 99:
            extracted["age"] = age_val

    # Family size
    fam_match = re.search(r"\bfamily\s+of\s+(\d{1,2})\b|\b(\d{1,2})\s+members?\b", lower)
    if fam_match:
        fam_val = int(fam_match.group(1) or fam_match.group(2))
        if 1 <= fam_val <= 15:
            extracted["family_size"] = fam_val
    elif any(p in lower for p in ["me and my spouse", "husband and wife", "couple"]):
        extracted["family_size"] = 2

    # Smoker status (only explicit)
    if re.search(r"\bnon[-\s]?smoker\b|\bdon'?t smoke\b|\bdo not smoke\b", lower):
        extracted["smoker"] = False
    elif re.search(r"\bsmoker\b|\bi smoke\b", lower):
        extracted["smoker"] = True

    # City
    for city in _KNOWN_CITIES:
        if re.search(rf"\b{city}\b", lower):
            extracted["city"] = "Bengaluru" if city == "bangalore" else city.title()
            break

    # Budget
    budget = _extract_amount_inr(
        message,
        [
            r"budget(?:\s+is|\s+of|\s+around|\s+under)?\s*(?:inr|rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|crore|crores|cr)?",
            r"(?:under|below|max(?:imum)?|up\s+to)\s*(?:inr|rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac)?\s*(?:per\s+year|annually|/\s*yr|premium)?",
        ],
    )
    if budget is not None and 1_000 <= budget <= 5_000_000:
        extracted["annual_budget_inr"] = budget

    # Desired coverage / sum insured
    coverage = _extract_amount_inr(
        message,
        [
            r"(?:coverage|cover|sum\s+insured|sum\s+assured|idv)(?:\s+of|\s+is|\s+around)?\s*(?:inr|rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|crore|crores|cr)?",
            r"\b([\d,]+(?:\.\d+)?)\s*(lakh|lakhs|lac|crore|crores|cr)\s*(?:cover|coverage|health|term|life|policy|plan)?",
        ],
    )
    if coverage is not None and coverage >= 50_000:
        extracted["desired_coverage_inr"] = coverage

    # Existing policy mention
    if any(p in lower for p in ["existing policy", "already have", "current policy", "corporate cover", "employer health"]):
        existing_hits = []
        if "corporate" in lower or "employer" in lower:
            existing_hits.append("Employer/corporate group policy")
        if "term" in lower and ("already have" in lower or "existing" in lower):
            existing_hits.append("Existing term policy")
        if "health" in lower and ("already have" in lower or "existing" in lower):
            existing_hits.append("Existing health policy")
        if not existing_hits:
            existing_hits.append("Customer mentioned existing policy (details pending)")
        extracted["existing_policies"] = existing_hits

    # Preferred features
    features = []
    for feat_label, kw_list in [
        ("Zero depreciation", ["zero dep", "zero depreciation", "bumper to bumper"]),
        ("No room rent cap", ["no room rent", "single private room", "room rent"]),
        ("Maternity cover", ["maternity", "pregnancy"]),
        ("Critical illness rider", ["critical illness"]),
        ("Cashless hospitals/garages", ["cashless"]),
        ("Short PED waiting period", ["waiting period", "pre-existing", "ped"]),
        ("Low/zero co-pay", ["co-pay", "copay", "no copay"]),
    ]:
        if any(kw in lower for kw in kw_list):
            features.append(feat_label)
    if features:
        extracted["preferred_features"] = features

    # Product mentions
    product_aliases = {
        "health_shield_plus": ["shield plus", "shield health", "arogya shield", "health shield"],
        "health_care_essential": ["care essential", "essential health", "suraksha care", "bharat care"],
        "health_family_prime": ["family prime", "prime floater", "prime family"],
        "term_pure_protect": ["pure protect", "pure term", "jeevan pure"],
        "term_income_guard": ["income guard", "monthly income term", "raksha income"],
        "motor_drive_comprehensive": ["drive comprehensive", "drive shield", "comprehensive motor"],
        "motor_zero_dep_elite": ["zero dep elite", "elite motor", "bumper elite"],
    }
    mentioned_products = [
        pid for pid, aliases in product_aliases.items() if any(a in lower for a in aliases)
    ]
    if mentioned_products:
        extracted["mentioned_products"] = mentioned_products
        if "category" not in extracted:
            prefix = mentioned_products[0].split("_")[0]
            if prefix in {"health", "term", "motor"}:
                extracted["category"] = prefix

    # Vehicle age for motor estimates
    v_age = re.search(r"(\d{1,2})\s*(?:year|yr)s?\s*old\s*(?:car|vehicle|suv|sedan|hatchback|auto)", lower)
    if v_age:
        extracted["vehicle_age_years"] = int(v_age.group(1))

    return extracted


def _classify_intent(message: str, context: Dict[str, Any]) -> str:
    lower = message.lower()

    if any(u in lower for u in _UNSUPPORTED_DOMAINS):
        return "unsupported_policy"

    # Follow-up / sales draft intents
    if any(p in lower for p in ["follow-up", "follow up", "draft email", "draft message", "whatsapp draft", "objection", "sales summary", "next steps for", "call script", "pitch"]):
        return "sales_followup"

    # Comparison intents (only when comparing products/plans, not general concepts like cashless vs reimbursement)
    has_compare_phrase = any(
        p in lower for p in ["compare", " vs ", "versus", "side by side", "better between", "which is better", "difference between"]
    )
    is_concept_only = any(p in lower for p in ["cashless and reimbursement", "cashless vs reimbursement"])
    if has_compare_phrase and not is_concept_only:
        if (
            len(context.get("mentioned_products") or []) >= 2
            or any(p in lower for p in ["plan", "plans", "policy", "policies", "product", "products", "shield plus", "care essential", "pure protect", "income guard", "zero dep", "comprehensive", "family prime"])
        ):
            return "product_comparison"

    # Premium estimate intent
    if any(p in lower for p in ["estimate premium", "calculate premium", "how much premium", "premium for", "cost for", "premium estimate", "quote estimate"]):
        return "premium_estimate"

    # Policy detail / RAG research questions
    if any(p in lower for p in [
        "waiting period", "exclusion", "not covered", "covered", "claim process", "cashless",
        "reimbursement", "suicide", "room rent", "co-pay", "copay", "maternity", "grace period",
        "free look", "free-look", "no claim bonus", "ncb", "idv", "depreciation", "clause",
        "pre-existing", "ped", "rider", "documents required", "policy document", "what does",
        "how long", "limit", "benefit", "contradict", "conflict",
    ]):
        return "policy_question"

    # Ambiguous / underspecified short queries (before generic recommendation catch-all)
    if (
        len(message.strip().split()) <= 6
        and not context.get("category")
        and not context.get("age")
        and not context.get("annual_budget_inr")
        and not context.get("desired_coverage_inr")
    ):
        return "ambiguous_or_missing_info"

    # Recommendation request
    if any(p in lower for p in ["recommend", "suggest", "best plan", "best policy", "good insurance", "which plan", "which policy", "need insurance", "looking for insurance", "advise"]):
        return "recommendation_request"

    return "policy_question"


def _identify_missing_info(intent: str, context: Dict[str, Any]) -> List[str]:
    missing: List[str] = []
    if intent in {"recommendation_request", "ambiguous_or_missing_info"}:
        if not context.get("category"):
            missing.append("Insurance category (health, term, or motor)")
        if not context.get("age") and context.get("category") in {"health", "term", None}:
            missing.append("Customer age")
        if not context.get("annual_budget_inr"):
            missing.append("Approximate annual budget (INR)")
        if not context.get("desired_coverage_inr"):
            missing.append("Desired coverage / sum insured (INR)")
        if context.get("category") == "health" and not context.get("family_size"):
            missing.append("Number of family members to cover")
    elif intent == "premium_estimate":
        if not context.get("category") and not context.get("mentioned_products"):
            missing.append("Insurance category or specific product")
        if not context.get("age"):
            missing.append("Age (for health/term demonstration formula)")
        if not context.get("desired_coverage_inr"):
            missing.append("Sum insured / IDV amount (INR)")
    return missing


def run_customer_understanding(state: CopilotState, db: Session) -> CopilotState:
    """Execute Agent 1: Customer Understanding & Context Extraction."""
    message = state.get("user_message", "")
    existing_ctx = dict(state.get("extracted_context") or {})
    long_term = state.get("long_term_memory") or {}
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])

    # Pre-populate from approved long-term memory without overriding new message values
    merged_ctx = dict(existing_ctx)
    lt_mapping = {
        "preferred_category": "category",
        "age": "age",
        "city": "city",
        "annual_budget_inr": "annual_budget_inr",
        "desired_coverage_inr": "desired_coverage_inr",
        "family_size": "family_size",
        "existing_policies": "existing_policies",
    }
    for lt_key, ctx_key in lt_mapping.items():
        if merged_ctx.get(ctx_key) is None and long_term.get(lt_key):
            merged_ctx[ctx_key] = long_term[lt_key]

    newly_extracted = _extract_entities(message)
    for k, v in newly_extracted.items():
        if isinstance(v, list) and isinstance(merged_ctx.get(k), list):
            merged_ctx[k] = list(dict.fromkeys([*merged_ctx[k], *v]))
        else:
            merged_ctx[k] = v

    intent = _classify_intent(message, merged_ctx)
    missing_info = _identify_missing_info(intent, merged_ctx)

    # Persist consented non-sensitive profile updates to DB when customer_id is linked
    customer_id = state.get("customer_id")
    if customer_id and state.get("save_memory_consent", True) and newly_extracted:
        profile_payload: Dict[str, Any] = {
            "customer_id": customer_id,
            "age": newly_extracted.get("age"),
            "city": newly_extracted.get("city"),
            "preferred_category": newly_extracted.get("category"),
            "annual_budget_inr": newly_extracted.get("annual_budget_inr"),
            "desired_coverage_inr": newly_extracted.get("desired_coverage_inr"),
            "family_size": newly_extracted.get("family_size"),
            "existing_policies": newly_extracted.get("existing_policies"),
            "source": "conversation",
            "consent_granted": True,
            "memory_updates": {},
        }
        if newly_extracted.get("preferred_features"):
            profile_payload["memory_updates"]["preferred_features"] = ", ".join(
                newly_extracted["preferred_features"]
            )
        if "smoker" in newly_extracted:
            profile_payload["memory_updates"]["smoker_status"] = (
                "Smoker" if newly_extracted["smoker"] else "Non-smoker"
            )
        has_updates = any(
            profile_payload.get(k) is not None
            for k in ["age", "city", "preferred_category", "annual_budget_inr", "desired_coverage_inr", "family_size", "existing_policies"]
        ) or bool(profile_payload["memory_updates"])
        if has_updates:
            res = save_customer_profile(db, profile_payload)
            tool_calls.append(res)

    # Build routing plan
    lower_msg = message.lower()
    if intent == "recommendation_request":
        route_plan = ["policy_research", "product_comparison", "sales_assistance"]
    elif intent == "product_comparison":
        if any(k in lower_msg for k in ["room rent", "waiting period", "exclusion", "clause", "limit", "suicide"]):
            route_plan = ["policy_research", "product_comparison"]
        else:
            route_plan = ["product_comparison"]
    elif intent == "premium_estimate":
        route_plan = ["product_comparison"]
    elif intent == "sales_followup":
        route_plan = ["policy_research", "sales_assistance"]
    elif intent == "ambiguous_or_missing_info":
        route_plan = ["compliance_guardrail"]
    else:
        route_plan = ["policy_research"]

    trace.append(
        {
            "agent": "Customer Understanding Agent",
            "status": "completed",
            "summary": (
                f"Classified intent='{intent}'. Extracted keys={sorted(newly_extracted.keys()) or ['none']}. "
                f"Missing details={len(missing_info)}. Planned route={route_plan}."
            ),
        }
    )

    return {
        **state,
        "extracted_context": merged_ctx,
        "intent": intent,
        "route_plan": route_plan,
        "missing_information": missing_info,
        "tool_calls": tool_calls,
        "agent_trace": trace,
    }
