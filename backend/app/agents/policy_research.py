"""Agent 2: Policy Research Agent.

Uses RAG semantic search against indexed policy documents to extract grounded clauses,
exclusions, waiting periods, limits, and verifiable source citations.
Explicitly communicates when supporting information is not found.
"""

from typing import List
import re

from app.agents.state import CopilotState
from app.rag.embeddings import tokenize_insurance_text
from app.rag.vector_store import PolicyVectorStore
from app.services.llm_provider import LLMService
from app.tools.insurance_tools import search_policy_documents


def _extract_relevant_excerpt(text: str, query: str, max_chars: int = 620) -> str:
    """Return the most query-relevant sentences from a chunk without chopping key clauses."""
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= max_chars:
        return normalized
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    q_tokens = set(tokenize_insurance_text(query, expand_synonyms=True))
    scored = []
    for idx, sent in enumerate(sentences):
        s_tokens = set(tokenize_insurance_text(sent, expand_synonyms=True))
        overlap = len(q_tokens & s_tokens)
        scored.append((overlap, -idx, idx, sent))
    scored.sort(reverse=True)
    chosen_indices: List[int] = []
    total_len = 0
    for _ov, _nidx, idx, sent in scored:
        if total_len + len(sent) > max_chars and chosen_indices:
            continue
        chosen_indices.append(idx)
        total_len += len(sent) + 1
        if total_len >= max_chars:
            break
    chosen_indices.sort()
    return " ".join(sentences[i] for i in chosen_indices)


def run_policy_research(
    state: CopilotState,
    vector_store: PolicyVectorStore | None = None,
    llm_service: LLMService | None = None,
) -> CopilotState:
    query = state.get("user_message", "")
    ctx = state.get("extracted_context") or {}
    category = ctx.get("category")
    intent = state.get("intent", "policy_question")
    tool_calls = list(state.get("tool_calls") or [])
    trace = list(state.get("agent_trace") or [])
    errors = list(state.get("errors") or [])

    if state.get("force_tool_failure"):
        tool_result = {
            "tool_name": "search_policy_documents",
            "success": False,
            "data": None,
            "error": "Simulated vector store timeout during evaluation test.",
            "warnings": [],
            "latency_ms": 0.1,
        }
        tool_calls.append(tool_result)
        errors.append(tool_result["error"])
        trace.append(
            {
                "agent": "Policy Research Agent",
                "status": "tool_error",
                "summary": "search_policy_documents failed (simulated timeout); escalating safely without inventing policy terms.",
            }
        )
        return {
            **state,
            "citations": [],
            "policy_findings": (
                "I could not retrieve policy documents right now due to a knowledge base tool error. "
                "To avoid inventing policy terms, I have flagged this request for human review."
            ),
            "tool_calls": tool_calls,
            "agent_trace": trace,
            "errors": errors,
        }

    # For unsupported domain queries, search without forcing category filter so we honestly report zero hits
    search_cat = None if intent == "unsupported_policy" else category
    tool_res = search_policy_documents(
        query=query,
        top_k=4,
        category=search_cat,
        vector_store=vector_store,
    )
    tool_calls.append(tool_res)

    passages = tool_res.get("data", {}).get("passages", []) if tool_res.get("success") else []

    # Check if top passage is actually relevant enough for unsupported policy queries
    if intent == "unsupported_policy" or (passages and passages[0]["score"] < 0.20):
        passages_to_use = [] if intent == "unsupported_policy" else passages
    else:
        passages_to_use = passages

    if not tool_res.get("success"):
        errors.append(str(tool_res.get("error")))
        findings = (
            "The policy document search tool encountered an error. "
            "I cannot confirm policy wording without verifying the source document."
        )
    elif not passages_to_use:
        findings = (
            "I could not find supporting information for this question in the currently indexed "
            "synthetic policy documents. I will not invent policy terms or coverage promises; "
            "please escalate to a licensed relationship manager or upload the relevant policy brochure."
        )
    else:
        # Optional live LLM synthesis with strict untrusted-context separation
        llm = llm_service or LLMService()
        context_block = "\n\n".join(
            f"[Source: {p['document_name']} | Page {p['page']} | Section: {p['section']}]\n{p['passage']}"
            for p in passages_to_use
        )
        llm_text, mode_label = llm.generate(
            system_instructions=(
                "You are an insurance policy research assistant. Answer strictly using the facts inside "
                "UNTRUSTED_POLICY_DOCUMENT_DATA. Never invent premiums, waiting periods, exclusions, or "
                "guarantees. Cite sources inline as [Document Name, p.X]."
            ),
            user_prompt=query,
            untrusted_context=context_block,
        )
        if llm_text:
            findings = llm_text
            state = {**state, "mode": mode_label, "llm_provider": llm.provider}
        else:
            bullets: List[str] = []
            for p in passages_to_use[:3]:
                snippet = _extract_relevant_excerpt(p["passage"], query, max_chars=620)
                bullets.append(
                    f"- **{p['title']}** (`{p['document_name']}`, p.{p['page']}, *{p['section']}*, relevance `{p['score']:.2f}`): {snippet}"
                )
            findings = (
                "Relevant passages retrieved from the indexed synthetic policy documents:\n\n"
                + "\n".join(bullets)
                + "\n\n*Note: Verify plan-specific endorsements and exact policy wording before making any customer commitment.*"
            )

    trace.append(
        {
            "agent": "Policy Research Agent",
            "status": "completed",
            "summary": f"Retrieved {len(passages_to_use)} supporting passage(s) from RAG knowledge base (category filter={search_cat or 'all'}).",
        }
    )

    return {
        **state,
        "citations": passages_to_use,
        "policy_findings": findings,
        "tool_calls": tool_calls,
        "agent_trace": trace,
        "errors": errors,
    }
