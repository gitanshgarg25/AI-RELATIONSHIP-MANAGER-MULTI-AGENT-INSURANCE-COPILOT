"""Shared LangGraph state definition for the multi-agent insurance copilot."""

from typing import Any, Dict, List, Optional, TypedDict


class CopilotState(TypedDict, total=False):
    # Input metadata
    user_message: str
    conversation_id: str
    customer_id: Optional[str]
    channel_mode: str  # rm_copilot | customer
    save_memory_consent: bool

    # Memory context
    short_term_history: List[Dict[str, str]]
    long_term_memory: Dict[str, Any]
    extracted_context: Dict[str, Any]

    # Safety & Routing
    input_safety: Dict[str, Any]
    intent: str
    route_plan: List[str]
    missing_information: List[str]
    ambiguity_notes: List[str]

    # Specialist outputs
    citations: List[Dict[str, Any]]
    policy_findings: str
    comparison_table: List[Dict[str, Any]]
    comparison_differences: List[str]
    compared_products: List[Dict[str, Any]]
    missing_product_info: Dict[str, List[str]]
    premium_estimate: Optional[Dict[str, Any]]
    sales_draft: Optional[Dict[str, Any]]

    # Draft & Compliance
    draft_response: str
    guardrail_report: Dict[str, Any]
    final_response: str
    mode: str
    llm_provider: str

    # Observability & Approvals
    agent_trace: List[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    requires_human_approval: bool
    approval_request_id: Optional[str]
    errors: List[str]
    force_tool_failure: bool  # Used only by deterministic evaluation tests
