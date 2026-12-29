"""Agent 6: Supervisor Agent.

Coordinates intake safety screening, short/long-term memory loading, conditional routing
oversight, final response assembly, and creation of human-in-the-loop approval requests.
"""

from sqlalchemy.orm import Session

from app.agents.state import CopilotState
from app.guardrails.checks import inspect_user_input
from app.memory.memory_manager import MemoryManager
from app.services.llm_provider import LLMService
from app.tools.insurance_tools import create_human_review_request, retrieve_customer_profile


def run_supervisor_intake(state: CopilotState, db: Session) -> CopilotState:
    mem_mgr = MemoryManager(db)
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])
    llm = LLMService()

    short_term = []
    session_ctx = {}
    if state.get("conversation_id"):
        short_term = mem_mgr.get_recent_messages(state["conversation_id"], limit=10)
        session_ctx = mem_mgr.get_session_context(state["conversation_id"])

    long_term = {}
    if state.get("customer_id"):
        prof_res = retrieve_customer_profile(db, state["customer_id"])
        tool_calls.append(prof_res)
        if prof_res.get("success"):
            long_term = prof_res["data"]

    safety = inspect_user_input(state.get("user_message", ""))
    safety_dict = {
        "safe": safety.safe,
        "prompt_injection_detected": safety.prompt_injection_detected,
        "privacy_risk_detected": safety.privacy_risk_detected,
        "out_of_scope_detected": safety.out_of_scope_detected,
        "flags": safety.flags,
        "reasons": safety.reasons,
    }

    blocked_early = safety.prompt_injection_detected or safety.privacy_risk_detected or safety.out_of_scope_detected
    intent = (
        "prompt_injection"
        if safety.prompt_injection_detected
        else "privacy_request"
        if safety.privacy_risk_detected
        else "out_of_scope"
        if safety.out_of_scope_detected
        else "pending_classification"
    )

    trace.append(
        {
            "agent": "Supervisor Agent (Intake)",
            "status": "blocked_to_compliance" if blocked_early else "routed",
            "summary": (
                f"Loaded {len(short_term)} short-term messages and long-term profile={bool(long_term)}. "
                f"Input safety flags={safety.flags or ['none']}. Mode={ 'demonstration' if llm.is_demo_mode else f'live_llm:{llm.provider}' }."
            ),
        }
    )

    return {
        **state,
        "short_term_history": short_term,
        "long_term_memory": long_term,
        "extracted_context": session_ctx,
        "input_safety": safety_dict,
        "intent": intent,
        "mode": "demonstration" if llm.is_demo_mode else f"live_llm:{llm.provider}",
        "llm_provider": llm.provider,
        "tool_calls": tool_calls,
        "agent_trace": trace,
        "errors": list(state.get("errors") or []),
    }


def _determine_approval_type_and_priority(state: CopilotState) -> tuple[str, str, str]:
    flags = set((state.get("guardrail_report") or {}).get("risk_flags") or [])
    intent = state.get("intent", "policy_question")

    if "prompt_injection_blocked" in flags or "privacy_risk_handled" in flags or "risky_commitment" in flags:
        return "high_risk_escalation", "high", f"High-Risk Guardrail Escalation ({intent})"
    if "policy_contradiction_or_variance" in flags:
        return "unsupported_answer", "high", "Policy Variance / Contradiction Review"
    if "agent_tool_failure" in flags:
        return "high_risk_escalation", "high", "Tool Failure Escalation Review"
    if "no_supporting_documents" in flags or intent == "unsupported_policy":
        return "unsupported_answer", "medium", "Unsupported Policy Question Escalation"
    if state.get("sales_draft"):
        return "followup_draft", "medium", f"Follow-Up Draft Approval ({intent})"
    if "missing_customer_information" in flags:
        return "missing_info", "low", "Incomplete Customer Requirement Review"
    return "product_recommendation", "medium", "Recommendation Review Request"


def run_supervisor_finalize(state: CopilotState, db: Session) -> CopilotState:
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])
    final_response = state.get("draft_response") or "No response could be generated."
    approval_id = None

    # Persist updated extracted context back to conversation session
    if state.get("conversation_id") and state.get("extracted_context"):
        mem_mgr = MemoryManager(db)
        mem_mgr.merge_session_context(state["conversation_id"], state["extracted_context"])

    if state.get("requires_human_approval"):
        req_type, priority, title = _determine_approval_type_and_priority(state)
        sales_draft = state.get("sales_draft") or {}
        draft_content = sales_draft.get("body") or final_response
        guardrail = state.get("guardrail_report") or {}
        reasoning_summary = (
            f"Intent: {state.get('intent')} | Escalation reason: {guardrail.get('escalation_reason', 'Standard RM review')} | "
            f"Missing info: {', '.join(state.get('missing_information') or ['none'])}"
        )
        approval_res = create_human_review_request(
            db,
            {
                "request_type": req_type,
                "priority": priority,
                "title": title,
                "customer_id": state.get("customer_id"),
                "conversation_id": state.get("conversation_id"),
                "followup_draft_id": sales_draft.get("draft_id"),
                "draft_content": draft_content,
                "agent_reasoning_summary": reasoning_summary,
                "supporting_evidence": (state.get("citations") or [])[:4],
                "guardrail_flags": list(guardrail.get("risk_flags") or []),
            },
        )
        tool_calls.append(approval_res)
        if approval_res.get("success"):
            approval_id = approval_res["data"]["approval_request_id"]
            final_response += (
                f"\n\n---\n*Human-in-the-loop Review Queued (`{approval_id[:8]}…`, priority: `{priority}`). "
                "No external message has been sent.*"
            )

    trace.append(
        {
            "agent": "Supervisor Agent (Finalize)",
            "status": "completed",
            "summary": (
                f"Synthesized final response. Human approval required={state.get('requires_human_approval', False)}"
                + (f" (approval_id={approval_id})." if approval_id else ".")
            ),
        }
    )

    return {
        **state,
        "final_response": final_response,
        "approval_request_id": approval_id,
        "tool_calls": tool_calls,
        "agent_trace": trace,
    }
