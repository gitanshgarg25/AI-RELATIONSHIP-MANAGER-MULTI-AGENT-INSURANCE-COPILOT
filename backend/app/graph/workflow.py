"""Compiled LangGraph StateGraph orchestrating all 6 specialized insurance agents."""

from typing import Optional

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.compliance_guardrail import run_compliance_guardrail
from app.agents.customer_understanding import run_customer_understanding
from app.agents.policy_research import run_policy_research
from app.agents.product_comparison import run_product_comparison
from app.agents.sales_assistance import run_sales_assistance
from app.agents.state import CopilotState
from app.agents.supervisor import run_supervisor_finalize, run_supervisor_intake
from app.rag.vector_store import PolicyVectorStore
from app.services.llm_provider import LLMService


def _route_after_intake(state: CopilotState) -> str:
    safety = state.get("input_safety") or {}
    if (
        safety.get("prompt_injection_detected")
        or safety.get("privacy_risk_detected")
        or safety.get("out_of_scope_detected")
    ):
        return "compliance_guardrail"
    return "customer_understanding"


def _route_after_understanding(state: CopilotState) -> str:
    plan = state.get("route_plan") or ["policy_research"]
    first = plan[0]
    if first in {"policy_research", "product_comparison", "sales_assistance", "compliance_guardrail"}:
        return first
    return "policy_research"


def _route_after_policy_research(state: CopilotState) -> str:
    plan = state.get("route_plan") or []
    intent = state.get("intent", "policy_question")
    if intent == "recommendation_request" or "product_comparison" in plan:
        return "product_comparison"
    if intent == "sales_followup":
        return "sales_assistance"
    return "compliance_guardrail"


def _route_after_product_comparison(state: CopilotState) -> str:
    intent = state.get("intent", "product_comparison")
    if intent == "recommendation_request":
        return "sales_assistance"
    return "compliance_guardrail"


def build_copilot_graph(
    db: Session,
    vector_store: Optional[PolicyVectorStore] = None,
    llm_service: Optional[LLMService] = None,
):
    """Build and compile the multi-agent LangGraph StateGraph bound to the active DB session."""
    workflow = StateGraph(CopilotState)

    workflow.add_node("supervisor_intake", lambda s: run_supervisor_intake(s, db))
    workflow.add_node("customer_understanding", lambda s: run_customer_understanding(s, db))
    workflow.add_node(
        "policy_research",
        lambda s: run_policy_research(s, vector_store=vector_store, llm_service=llm_service),
    )
    workflow.add_node("product_comparison", lambda s: run_product_comparison(s, db))
    workflow.add_node(
        "sales_assistance", lambda s: run_sales_assistance(s, db, llm_service=llm_service)
    )
    workflow.add_node("compliance_guardrail", run_compliance_guardrail)
    workflow.add_node("supervisor_finalize", lambda s: run_supervisor_finalize(s, db))

    workflow.add_edge(START, "supervisor_intake")
    workflow.add_conditional_edges(
        "supervisor_intake",
        _route_after_intake,
        {
            "compliance_guardrail": "compliance_guardrail",
            "customer_understanding": "customer_understanding",
        },
    )
    workflow.add_conditional_edges(
        "customer_understanding",
        _route_after_understanding,
        {
            "policy_research": "policy_research",
            "product_comparison": "product_comparison",
            "sales_assistance": "sales_assistance",
            "compliance_guardrail": "compliance_guardrail",
        },
    )
    workflow.add_conditional_edges(
        "policy_research",
        _route_after_policy_research,
        {
            "product_comparison": "product_comparison",
            "sales_assistance": "sales_assistance",
            "compliance_guardrail": "compliance_guardrail",
        },
    )
    workflow.add_conditional_edges(
        "product_comparison",
        _route_after_product_comparison,
        {
            "sales_assistance": "sales_assistance",
            "compliance_guardrail": "compliance_guardrail",
        },
    )
    workflow.add_edge("sales_assistance", "compliance_guardrail")
    workflow.add_edge("compliance_guardrail", "supervisor_finalize")
    workflow.add_edge("supervisor_finalize", END)

    return workflow.compile()


def run_copilot_workflow(
    db: Session,
    user_message: str,
    conversation_id: str,
    customer_id: Optional[str] = None,
    channel_mode: str = "rm_copilot",
    save_memory_consent: bool = True,
    vector_store: Optional[PolicyVectorStore] = None,
    llm_service: Optional[LLMService] = None,
    force_tool_failure: bool = False,
) -> CopilotState:
    """Invoke the compiled multi-agent LangGraph workflow."""
    graph = build_copilot_graph(db=db, vector_store=vector_store, llm_service=llm_service)
    initial_state: CopilotState = {
        "user_message": user_message,
        "conversation_id": conversation_id,
        "customer_id": customer_id,
        "channel_mode": channel_mode,
        "save_memory_consent": save_memory_consent,
        "force_tool_failure": force_tool_failure,
        "agent_trace": [],
        "tool_calls": [],
        "citations": [],
        "errors": [],
    }
    return graph.invoke(initial_state)
