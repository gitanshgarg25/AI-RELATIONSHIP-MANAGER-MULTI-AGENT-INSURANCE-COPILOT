"""Agent 4: Sales Assistance Agent.

Prepares personalized product summaries, customer follow-up drafts (never auto-sent),
potential objection handling notes, and next steps for the relationship manager.
"""

from typing import List

from sqlalchemy.orm import Session

from app.agents.state import CopilotState
from app.services.llm_provider import LLMService
from app.tools.insurance_tools import create_followup_draft


def _build_objections_and_next_steps(ctx: dict, missing_info: List[str]) -> tuple[List[str], List[str]]:
    category = ctx.get("category", "insurance")
    objections = [
        "Premium affordability vs. coverage depth — walk through deductible/co-pay trade-offs without fabricating discounts.",
        "Waiting period concerns — clarify initial, specific-illness, and PED waiting periods from the policy wording.",
    ]
    if category == "motor":
        objections = [
            "Zero-depreciation add-on cost vs. out-of-pocket parts claim deduction.",
            "IDV valuation questions — confirm insured declared value against insurer schedule.",
        ]
    elif category == "term":
        objections = [
            "Term tenure selection — verify retirement age and dependent obligations with the customer.",
            "Medical underwriting disclosures — stress complete disclosure of smoking/health history.",
        ]

    next_steps = []
    if missing_info:
        next_steps.append(f"Collect missing information first: {', '.join(missing_info)}.")
    next_steps.extend(
        [
            "Review policy wording citations and any missing catalog fields before sending the draft.",
            "Approve, edit, or reject this draft in the Human Review Centre (nothing is auto-sent).",
            "Schedule a brief discovery call to confirm underwriting eligibility and official insurer quotes.",
        ]
    )
    return objections, next_steps


def run_sales_assistance(
    state: CopilotState,
    db: Session,
    llm_service: LLMService | None = None,
) -> CopilotState:
    ctx = state.get("extracted_context") or {}
    long_term = state.get("long_term_memory") or {}
    customer_name = long_term.get("full_name") or "Customer"
    category = (ctx.get("category") or "insurance").title()
    compared = state.get("compared_products") or []
    missing_info = state.get("missing_information") or []
    premium_est = state.get("premium_estimate")
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])

    objections, next_steps = _build_objections_and_next_steps(ctx, missing_info)
    product_names = [p["name"] for p in compared]
    prod_line = ", ".join(product_names) if product_names else f"suitable {category} options (to be finalized after collecting details)"

    est_line = ""
    if premium_est:
        est_line = (
            f"\nIllustrative starting estimate ({premium_est['product_name']}): "
            f"INR {premium_est['estimated_annual_premium_inr']:,.0f}/year "
            f"(DEMO FORMULA ESTIMATE ONLY — subject to official insurer underwriting and taxes).\n"
        )

    missing_line = (
        "\nTo prepare a tailored comparison for you, could you please confirm:\n"
        + "\n".join(f"- {m}" for m in missing_info)
        + "\n"
        if missing_info
        else ""
    )

    channel = "whatsapp" if "whatsapp" in state.get("user_message", "").lower() else "email"
    subject = f"Follow-up: Your {category} Insurance Options (Draft for RM Review)"

    llm = llm_service or LLMService()
    llm_draft, _ = llm.generate(
        system_instructions=(
            "Draft a concise, transparent, polite follow-up message from an insurance relationship manager "
            "to a customer. Do not guarantee claim approval or returns, do not fabricate premiums, and mark "
            "missing information clearly."
        ),
        user_prompt=(
            f"Customer name: {customer_name}\nCategory: {category}\nProducts discussed: {prod_line}\n"
            f"Missing info: {missing_info}\nPremium estimate: {est_line or 'None'}\nChannel: {channel}"
        ),
    )

    body = llm_draft or (
        f"Hello {customer_name},\n\n"
        f"Thank you for speaking with us about {category.lower()} insurance coverage. "
        f"Based on the details shared so far, we have shortlisted the following synthetic demonstration options "
        f"for review: {prod_line}.\n"
        f"{est_line}"
        f"{missing_line}\n"
        "Please note that all figures shared during this preliminary review are illustrative and subject to "
        "official policy wording, exclusions, waiting periods, and insurer underwriting.\n\n"
        "Would you be available for a 15-minute call this week to review the comparison and confirm your requirements?\n\n"
        "Warm regards,\nRelationship Manager (Draft — Pending Human Approval)"
    )

    draft_res = create_followup_draft(
        db,
        {
            "customer_id": state.get("customer_id"),
            "conversation_id": state.get("conversation_id"),
            "subject": subject,
            "body": body,
            "channel": channel,
            "objections_addressed": objections,
            "next_steps": next_steps,
        },
    )
    tool_calls.append(draft_res)

    sales_draft = {
        "draft_id": draft_res.get("data", {}).get("draft_id") if draft_res.get("success") else None,
        "subject": subject,
        "body": body,
        "channel": channel,
        "objections_addressed": objections,
        "next_steps": next_steps,
        "sent_externally": False,
        "status": "draft_pending_approval",
    }

    trace.append(
        {
            "agent": "Sales Assistance Agent",
            "status": "completed",
            "summary": (
                f"Prepared {channel} follow-up draft (draft_id={sales_draft['draft_id']}), "
                f"{len(objections)} objection note(s), and {len(next_steps)} next step(s). Marked pending approval (never auto-sent)."
            ),
        }
    )

    return {
        **state,
        "sales_draft": sales_draft,
        "tool_calls": tool_calls,
        "agent_trace": trace,
    }
