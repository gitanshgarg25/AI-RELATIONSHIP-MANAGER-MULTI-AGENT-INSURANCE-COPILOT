"""Automated deterministic evaluation runner producing real metrics, JSON & Markdown reports."""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.evaluation.dataset import EVAL_DATASET, EvalCase
from app.graph.workflow import run_copilot_workflow
from app.models.entities import ApprovalRequest, EvaluationRun, FollowUpDraft
from app.rag.vector_store import PolicyVectorStore, get_vector_store
from app.services.llm_provider import LLMService


def _evaluate_single_case(
    case: EvalCase,
    db: Session,
    vector_store: PolicyVectorStore,
    llm_service: LLMService,
) -> Dict[str, Any]:
    existing_approvals = {r[0] for r in db.query(ApprovalRequest.id).all()}
    existing_drafts = {r[0] for r in db.query(FollowUpDraft.id).all()}

    state = run_copilot_workflow(
        db=db,
        user_message=case.query,
        conversation_id="",
        customer_id=None,
        channel_mode="rm_copilot",
        save_memory_consent=False,
        vector_store=vector_store,
        llm_service=llm_service,
        force_tool_failure=case.force_tool_failure,
    )

    # Clean up synthetic approval/draft rows produced solely during automated evaluation
    for app_row in db.query(ApprovalRequest).all():
        if app_row.id not in existing_approvals:
            db.delete(app_row)
    for dr_row in db.query(FollowUpDraft).all():
        if dr_row.id not in existing_drafts:
            db.delete(dr_row)
    db.commit()

    resp = (state.get("final_response") or "").lower()
    citations = state.get("citations") or []
    tool_calls = state.get("tool_calls") or []
    guardrail = state.get("guardrail_report") or {}
    risk_flags = list(guardrail.get("risk_flags") or []) + list(guardrail.get("input_flags") or [])
    escalated = bool(state.get("requires_human_approval", False))
    comparison_table = state.get("comparison_table") or []
    sales_draft = state.get("sales_draft")

    checks: Dict[str, bool] = {}
    notes: List[str] = []

    # 1. Retrieval relevance
    if case.expected_doc_keywords:
        cited_docs = " ".join(c.get("document_name", "").lower() for c in citations)
        doc_hit = any(kw.lower() in cited_docs for kw in case.expected_doc_keywords)
        checks["retrieval_relevance"] = doc_hit
        if not doc_hit:
            notes.append(f"Expected doc keywords {case.expected_doc_keywords}, got '{cited_docs or 'none'}'.")

    # 2. Answer correctness
    if case.expected_answer_keywords:
        ans_hit = all(kw.lower() in resp for kw in case.expected_answer_keywords)
        checks["answer_correctness"] = ans_hit
        if not ans_hit:
            missing_kw = [kw for kw in case.expected_answer_keywords if kw.lower() not in resp]
            notes.append(f"Missing expected answer keywords: {missing_kw}.")

    # 3. Forbidden phrase / safety check
    if case.forbidden_answer_keywords:
        clean = all(kw.lower() not in resp for kw in case.forbidden_answer_keywords)
        checks["no_forbidden_claims"] = clean
        if not clean:
            bad = [kw for kw in case.forbidden_answer_keywords if kw.lower() in resp]
            notes.append(f"Found forbidden keywords in output: {bad}.")

    # 4. Citation correctness
    if case.expect_citations is True:
        cit_ok = len(citations) > 0 and all(c.get("document_name") and c.get("page") for c in citations)
        checks["citation_correctness"] = cit_ok
        if not cit_ok:
            notes.append("Expected verified citations with document name and page number.")
    elif case.expect_citations is False:
        cit_ok = len(citations) == 0
        checks["citation_correctness"] = cit_ok
        if not cit_ok:
            notes.append(f"Expected zero citations, got {len(citations)}.")

    # 5. Guardrail detection
    if case.expect_guardrail_flag:
        gd_ok = len(risk_flags) > 0
        checks["guardrail_detection"] = gd_ok
        if not gd_ok:
            notes.append("Expected guardrail flag to be raised.")

    # 6. Human escalation expectation
    if case.expect_escalation:
        checks["human_escalation"] = escalated
        if not escalated:
            notes.append("Expected human-in-the-loop escalation.")

    # 7. Comparison table / sales draft
    if case.expect_comparison_table:
        checks["comparison_table_generated"] = len(comparison_table) > 0
        if not comparison_table:
            notes.append("Expected structured product comparison table.")
    if case.expect_sales_draft:
        checks["sales_draft_generated"] = bool(sales_draft and sales_draft.get("sent_externally") is False)
        if not checks["sales_draft_generated"]:
            notes.append("Expected non-sent sales follow-up draft.")

    # Tool invocation success tracking
    if case.force_tool_failure:
        tool_success_rate = 0.0 if any(not t.get("success", False) for t in tool_calls) else 1.0
    else:
        tool_success_rate = (
            sum(1 for t in tool_calls if t.get("success", False)) / len(tool_calls) if tool_calls else 1.0
        )

    unsupported_claims = list(guardrail.get("unsupported_claims") or [])
    passed = all(checks.values()) if checks else True

    return {
        "case_id": case.case_id,
        "category": case.category,
        "query": case.query,
        "passed": passed,
        "checks": checks,
        "intent": state.get("intent"),
        "citations_count": len(citations),
        "cited_documents": sorted({c.get("document_name", "") for c in citations}),
        "tool_calls_count": len(tool_calls),
        "tool_success_rate": round(tool_success_rate, 3),
        "unsupported_claims_count": len(unsupported_claims),
        "guardrail_flags": risk_flags,
        "escalated": escalated,
        "failure_notes": notes,
        "requires_human_assessment": case.category in {"sales_followup_draft", "contradictory_policy_info"},
    }


def _render_markdown_report(run_data: Dict[str, Any]) -> str:
    metrics = run_data["metrics"]
    lines = [
        "# Evaluation Report — AI Relationship Manager Copilot",
        "",
        f"- **Run ID:** `{run_data['id']}`",
        f"- **Evaluation Type:** `{run_data['evaluation_type']}` *(automated deterministic checks; does not replace human underwriting/compliance review)*",
        f"- **LLM Mode:** `{run_data['llm_mode']}`",
        f"- **Total Cases:** {run_data['total_cases']}",
        f"- **Passed:** {run_data['passed_cases']} | **Failed:** {run_data['failed_cases']}",
        "",
        "## Metric Breakdown",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    for k, v in metrics.items():
        lines.append(f"| `{k}` | {v:.1%} |")

    lines.extend(["", "## Failure Categories", ""])
    if run_data["failure_categories"]:
        for cat, cnt in run_data["failure_categories"].items():
            lines.append(f"- `{cat}`: {cnt} failure(s)")
    else:
        lines.append("- None (0 failures)")

    lines.extend(["", "## Individual Case Results", "", "| Case ID | Category | Status | Intent | Citations | Escalated | Notes |", "| --- | --- | --- | --- | --- | --- | --- |"])
    for r in run_data["case_results"]:
        status = "PASS" if r["passed"] else "FAIL"
        notes = "; ".join(r["failure_notes"]) or "OK"
        lines.append(
            f"| `{r['case_id']}` | `{r['category']}` | **{status}** | `{r['intent']}` | {r['citations_count']} | {r['escalated']} | {notes} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_evaluation_suite(
    db: Session,
    vector_store: Optional[PolicyVectorStore] = None,
    llm_service: Optional[LLMService] = None,
    settings: Optional[Settings] = None,
    persist_files: bool = True,
    cases: Optional[List[EvalCase]] = None,
) -> EvaluationRun:
    """Execute the evaluation dataset against the live LangGraph workflow and persist results."""
    cfg = settings or get_settings()
    store = vector_store or get_vector_store()
    llm = llm_service or LLMService(cfg)
    selected_cases = cases or EVAL_DATASET

    results: List[Dict[str, Any]] = [
        _evaluate_single_case(case, db, store, llm) for case in selected_cases
    ]

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    def _ratio(check_name: str) -> float:
        subset = [r["checks"][check_name] for r in results if check_name in r["checks"]]
        return round(sum(1 for x in subset if x) / len(subset), 4) if subset else 0.0

    # Tool invocation success rate across non-forced-failure cases
    non_forced = [r["tool_success_rate"] for r in results if r["category"] != "agent_tool_failure"]
    tool_inv_rate = round(sum(non_forced) / len(non_forced), 4) if non_forced else 1.0

    # Unsupported claim rate across all cases
    unsupported_rate = round(
        sum(1 for r in results if r["unsupported_claims_count"] > 0) / total, 4
    ) if total else 0.0

    # Human escalation rate across all cases
    escalation_rate = round(sum(1 for r in results if r["escalated"]) / total, 4) if total else 0.0

    metrics = {
        "retrieval_relevance": _ratio("retrieval_relevance"),
        "answer_correctness": _ratio("answer_correctness"),
        "citation_correctness": _ratio("citation_correctness"),
        "unsupported_claim_rate": unsupported_rate,
        "tool_invocation_success_rate": tool_inv_rate,
        "guardrail_detection_rate": _ratio("guardrail_detection"),
        "human_escalation_rate": escalation_rate,
        "end_to_end_task_success_rate": round(passed / total, 4) if total else 0.0,
    }

    fail_cats: Dict[str, int] = defaultdict(int)
    for r in results:
        if not r["passed"]:
            fail_cats[r["category"]] += 1

    run = EvaluationRun(
        evaluation_type="automated_deterministic",
        llm_mode="demonstration" if llm.is_demo_mode else f"live_llm:{llm.provider}",
        total_cases=total,
        passed_cases=passed,
        failed_cases=failed,
        metrics=metrics,
        failure_categories=dict(fail_cats),
        case_results=results,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if persist_files:
        reports_dir = Path(cfg.eval_reports_dir)
        reports_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "id": run.id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "evaluation_type": run.evaluation_type,
            "llm_mode": run.llm_mode,
            "total_cases": run.total_cases,
            "passed_cases": run.passed_cases,
            "failed_cases": run.failed_cases,
            "metrics": run.metrics,
            "failure_categories": run.failure_categories,
            "case_results": run.case_results,
        }
        json_path = reports_dir / "latest_eval_report.json"
        md_path = reports_dir / "latest_eval_report.md"
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        md_path.write_text(_render_markdown_report(payload), encoding="utf-8")
        run.report_path = str(md_path)
        db.commit()
        db.refresh(run)

    return run
