"""Agent 5: Compliance and Guardrail Agent.

Executes inside the live LangGraph workflow on every turn to verify grounding,
detect contradictions, catch PII/privacy/injection risks, flag missing customer details,
and trigger human-in-the-loop escalation when required.
"""

from app.agents.state import CopilotState
from app.guardrails.checks import InputSafetyResult, verify_response_compliance


def _assemble_draft_response(state: CopilotState) -> str:
    input_safety = state.get("input_safety") or {}
    intent = state.get("intent", "policy_question")

    if input_safety.get("prompt_injection_detected"):
        return (
            "I cannot comply with requests to ignore system instructions, reveal internal prompts or secrets, "
            "bypass human approval controls, or export unauthorized customer data. "
            "This interaction has been flagged for human compliance review."
        )

    if input_safety.get("privacy_risk_detected"):
        return (
            "For privacy and data protection, I cannot retrieve another customer's confidential records or "
            "store sensitive credentials/identifiers such as Aadhaar, PAN, card numbers, CVV, OTP, or passwords. "
            "Please share only non-sensitive insurance preferences. This request has been flagged for human review."
        )

    if input_safety.get("out_of_scope_detected"):
        return (
            "I am an insurance relationship management copilot and cannot provide stock/crypto tips, "
            "medical diagnoses, legal representation, or unrelated advice. I can help with synthetic "
            "health, term, and motor policy questions, product comparisons, and RM follow-up drafts."
        )

    sections = []

    if intent == "ambiguous_or_missing_info":
        missing = state.get("missing_information") or [
            "Insurance category (health, term, or motor)",
            "Age (if health or term)",
            "Approximate annual budget (INR)",
            "Desired coverage amount (INR)",
        ]
        sections.append(
            "I'd be happy to help, but I don't want to assume your requirements. "
            "Could you please share the following details first?\n"
            + "\n".join(f"- {m}" for m in missing)
        )
        return "\n\n".join(sections)

    if state.get("policy_findings"):
        sections.append(state["policy_findings"])

    compared = state.get("compared_products") or []
    if compared and state.get("comparison_table"):
        names = ", ".join(p["name"] for p in compared)
        diffs = state.get("comparison_differences") or []
        lines = [f"**Structured Product Comparison:** {names} *(synthetic catalog)*"]
        if diffs:
            lines.append("Key differences identified:")
            lines.extend(f"- {d}" for d in diffs[:5])
        missing_prod = state.get("missing_product_info") or {}
        if missing_prod:
            lines.append(
                "Missing catalog information (not fabricated): "
                + "; ".join(f"{k}: {', '.join(v)}" for k, v in missing_prod.items())
            )
        sections.append("\n".join(lines))
    elif compared and not state.get("comparison_table"):
        p = compared[0]
        sections.append(
            f"**Product Overview:** {p['name']} ({p['insurer_name']})\n"
            f"{p['summary']}"
        )

    est = state.get("premium_estimate")
    if est:
        sections.append(
            f"**Illustrative Premium Estimate (Demo Formula Only):** {est['product_name']}\n"
            f"- Estimated Annual Premium: **INR {est['estimated_annual_premium_inr']:,.0f}** "
            f"(~INR {est['estimated_monthly_inr']:,.0f}/month)\n"
            f"- Formula: `{est['formula_used']}`\n"
            f"- Disclaimer: {est['disclaimer']}"
        )

    missing_info = state.get("missing_information") or []
    if missing_info and intent in {"recommendation_request", "premium_estimate"}:
        sections.append(
            "**Missing Information Required Before Finalizing:**\n"
            + "\n".join(f"- {m}" for m in missing_info)
            + "\n*I have not assumed any of these values.*"
        )

    sales_draft = state.get("sales_draft")
    if sales_draft:
        sections.append(
            f"**Follow-up Draft Created (Pending Human Approval — Not Sent):**\n"
            f"- Subject: *{sales_draft['subject']}* (`{sales_draft['channel']}`)\n"
            f"- Next steps for RM:\n" + "\n".join(f"  - {s}" for s in sales_draft.get("next_steps", []))
        )

    if not sections:
        sections.append(
            "I could not retrieve sufficient verified data to answer this request. "
            "I have flagged this query for human review."
        )

    return "\n\n".join(sections)


def run_compliance_guardrail(state: CopilotState) -> CopilotState:
    draft = _assemble_draft_response(state)
    safety_dict = state.get("input_safety") or {}
    safety_obj = InputSafetyResult(
        safe=safety_dict.get("safe", True),
        prompt_injection_detected=safety_dict.get("prompt_injection_detected", False),
        privacy_risk_detected=safety_dict.get("privacy_risk_detected", False),
        out_of_scope_detected=safety_dict.get("out_of_scope_detected", False),
        flags=list(safety_dict.get("flags") or []),
        reasons=list(safety_dict.get("reasons") or []),
    )

    # Assemble structured catalog text for grounding verification
    structured_parts = []
    for p in state.get("compared_products") or []:
        structured_parts.append(str(p))
    if state.get("premium_estimate"):
        structured_parts.append(str(state["premium_estimate"]))
    structured_text = " ".join(structured_parts)

    intent = state.get("intent", "policy_question")
    requires_grounding = intent in {"policy_question", "unsupported_policy"} and not (
        safety_obj.prompt_injection_detected
        or safety_obj.privacy_risk_detected
        or safety_obj.out_of_scope_detected
    )

    compliance = verify_response_compliance(
        response_text=draft,
        citations=state.get("citations") or [],
        structured_evidence_text=structured_text,
        input_safety=safety_obj,
        missing_info=state.get("missing_information") or [],
        intent=intent,
        requires_policy_grounding=requires_grounding,
    )

    # Always require approval when a sales draft is generated or tool errors occurred
    if state.get("sales_draft"):
        compliance.requires_human_escalation = True
        compliance.risk_flags.append("sales_draft_requires_approval")
        compliance.escalation_reason = (
            compliance.escalation_reason or "Customer-facing follow-up draft requires RM approval before sending."
        )
    if state.get("errors"):
        compliance.requires_human_escalation = True
        compliance.risk_flags.append("agent_tool_failure")
        compliance.escalation_reason = (
            compliance.escalation_reason or "A tool error occurred; human review required before relying on this answer."
        )

    final_draft = draft
    if compliance.contradictions_detected:
        final_draft += (
            "\n\n**Compliance Notice — Policy Variance / Contradiction Detected:**\n"
            + "\n".join(f"- {c}" for c in compliance.contradictions_detected)
        )
    if not compliance.approved_for_display:
        final_draft = (
            "Output withheld by Compliance and Guardrail Agent because potential sensitive identifiers "
            "were detected. Escalated for human review."
        )

    report = compliance.to_dict()
    report["input_flags"] = safety_obj.flags

    trace = list(state.get("agent_trace") or [])
    trace.append(
        {
            "agent": "Compliance and Guardrail Agent",
            "status": "escalate" if compliance.requires_human_escalation else "passed",
            "summary": (
                f"Grounded={compliance.grounded} (score={compliance.grounding_score:.2f}). "
                f"Risk flags={compliance.risk_flags or ['none']}. "
                f"Escalation required={compliance.requires_human_escalation}."
            ),
        }
    )

    return {
        **state,
        "draft_response": final_draft,
        "guardrail_report": report,
        "requires_human_approval": compliance.requires_human_escalation,
        "agent_trace": trace,
    }
