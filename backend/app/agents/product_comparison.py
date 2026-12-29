"""Agent 3: Product Comparison Agent.

Compares structured products from SQLAlchemy catalog and calculates clearly labelled
demonstration premium estimates. Never fabricates missing premiums or benefits.
"""

from typing import List

from sqlalchemy.orm import Session

from app.agents.state import CopilotState
from app.models.entities import Product
from app.tools.insurance_tools import (
    calculate_premium_estimate,
    compare_insurance_products,
    get_product_details,
)


def _select_candidate_product_ids(db: Session, ctx: dict, limit: int = 3) -> List[str]:
    mentioned = ctx.get("mentioned_products") or []
    if len(mentioned) >= 2:
        return mentioned[:limit]
    category = ctx.get("category")
    query = db.query(Product)
    if category in {"health", "term", "motor"}:
        query = query.filter(Product.category == category)
    rows = query.order_by(Product.id.asc()).limit(limit).all()
    ids = [r.id for r in rows]
    if mentioned and mentioned[0] not in ids:
        ids = [mentioned[0], *ids][:limit]
    return ids


def run_product_comparison(state: CopilotState, db: Session) -> CopilotState:
    ctx = state.get("extracted_context") or {}
    intent = state.get("intent", "product_comparison")
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])
    errors = list(state.get("errors") or [])

    candidate_ids = _select_candidate_product_ids(db, ctx)

    comparison_table = []
    differences = []
    compared_products = []
    missing_product_info = {}
    premium_estimate = None

    if len(candidate_ids) >= 2:
        cmp_res = compare_insurance_products(db, candidate_ids)
        tool_calls.append(cmp_res)
        if cmp_res.get("success"):
            data = cmp_res["data"]
            comparison_table = data.get("comparison_table", [])
            differences = data.get("differences", [])
            compared_products = data.get("products", [])
            missing_product_info = data.get("missing_information", {})
        else:
            errors.append(str(cmp_res.get("error")))
    elif len(candidate_ids) == 1:
        det_res = get_product_details(db, candidate_ids[0])
        tool_calls.append(det_res)
        if det_res.get("success"):
            compared_products = [det_res["data"]]
        else:
            errors.append(str(det_res.get("error")))

    # Calculate demonstration premium estimate when requested or when core inputs are present
    should_estimate = intent == "premium_estimate" or (
        intent == "recommendation_request" and ctx.get("age") and ctx.get("desired_coverage_inr")
    )
    if should_estimate and candidate_ids:
        target_id = (ctx.get("mentioned_products") or candidate_ids)[0]
        if ctx.get("age") and ctx.get("desired_coverage_inr"):
            tier = "tier1" if ctx.get("city") in {"Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Gurgaon", "Gurugram", "Noida"} else "tier2"
            est_res = calculate_premium_estimate(
                db,
                {
                    "product_id": target_id,
                    "age": int(ctx["age"]),
                    "sum_insured_inr": float(ctx["desired_coverage_inr"]),
                    "family_size": int(ctx.get("family_size") or 1),
                    "smoker": bool(ctx.get("smoker", False)),
                    "city_tier": tier,
                    "vehicle_age_years": ctx.get("vehicle_age_years"),
                    "vehicle_idv_inr": float(ctx["desired_coverage_inr"]) if ctx.get("category") == "motor" else None,
                },
            )
            tool_calls.append(est_res)
            if est_res.get("success"):
                premium_estimate = est_res["data"]
            else:
                errors.append(str(est_res.get("error")))

    trace.append(
        {
            "agent": "Product Comparison Agent",
            "status": "completed",
            "summary": (
                f"Compared {len(compared_products)} product(s) ({', '.join(p['id'] for p in compared_products) or 'none'}). "
                f"Differences={len(differences)}, Premium estimate computed={bool(premium_estimate)}."
            ),
        }
    )

    return {
        **state,
        "comparison_table": comparison_table,
        "comparison_differences": differences,
        "compared_products": compared_products,
        "missing_product_info": missing_product_info,
        "premium_estimate": premium_estimate,
        "tool_calls": tool_calls,
        "agent_trace": trace,
        "errors": errors,
    }
