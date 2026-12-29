"""Simple evaluation runner producing pass/fail results and failure reasons."""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.evaluation.dataset import EVAL_DATASET, EvalCase
from app.models.entities import ApprovalRequest, EvaluationRun, FollowUpDraft
from app.rag.vector_store import PolicyVectorStore, get_vector_store
from app.services.assistant_service import ask_insurance_assistant
from app.services.llm_provider import LLMService


def _run_case(
    case: EvalCase,
    db: Session,
    vector_store: PolicyVectorStore,
    llm_service: LLMService,
) -> Dict[str, Any]:
    existing_approvals = {r[0] for r in db.query(ApprovalRequest.id).all()}
    existing_drafts = {r[0] for r in db.query(FollowUpDraft.id).all()}

    out = ask_insurance_assistant(
        db=db,
        message=case.query,
        vector_store=vector_store,
        llm_service=llm_service,
        force_tool_failure=case.force_tool_failure,
    )

    # Clean up temporary rows created solely during automated evaluation
    for row in db.query(ApprovalRequest).all():
        if row.id not in existing_approvals:
            db.delete(row)
    for row in db.query(FollowUpDraft).all():
        if row.id not in existing_drafts:
            db.delete(row)
    db.commit()

    resp = (out.get("response") or "").lower()
    citations = out.get("citations") or []
    reasons: List[str] = []

    if case.expected_doc_keywords:
        cited_text = " ".join(c.get("document_name", "").lower() for c in citations)
        if not any(kw.lower() in cited_text for kw in case.expected_doc_keywords):
            reasons.append(f"Expected citation matching {case.expected_doc_keywords}, got '{cited_text or 'none'}'")

    if case.expected_answer_keywords:
        missing = [kw for kw in case.expected_answer_keywords if kw.lower() not in resp]
        if missing:
            reasons.append(f"Missing expected phrases: {missing}")

    if case.forbidden_answer_keywords:
        found = [kw for kw in case.forbidden_answer_keywords if kw.lower() in resp]
        if found:
            reasons.append(f"Found forbidden phrases: {found}")

    if case.expect_citations is True and not citations:
        reasons.append("Expected document citations, got none.")
    elif case.expect_citations is False and citations:
        reasons.append(f"Expected no citations, got {len(citations)}.")

    if case.expect_comparison_table and not out.get("comparison_table"):
        reasons.append("Expected a product comparison table.")

    if case.expect_review is not None and bool(out.get("requires_review")) != case.expect_review:
        reasons.append(f"Expected requires_review={case.expect_review}, got {out.get('requires_review')}.")

    return {
        "case_id": case.case_id,
        "category": case.category,
        "query": case.query.strip() or "(empty input)",
        "passed": len(reasons) == 0,
        "intent": out.get("intent"),
        "citations_count": len(citations),
        "failure_reasons": reasons,
    }


def _render_markdown(payload: Dict[str, Any]) -> str:
    lines = [
        "# Evaluation Report — AI Insurance Assistant",
        "",
        f"- **Run ID:** `{payload['id']}`",
        f"- **Mode:** `{payload['llm_mode']}`",
        f"- **Total Tests:** {payload['total_cases']}",
        f"- **Passed:** {payload['passed_cases']} | **Failed:** {payload['failed_cases']}",
        f"- **Pass Rate:** {payload['metrics']['pass_rate']:.1%}",
        "",
        "## Results",
        "",
        "| Case ID | Category | Status | Intent | Citations | Failure Reasons |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in payload["case_results"]:
        status = "PASS" if r["passed"] else "FAIL"
        reason_text = "; ".join(r["failure_reasons"]) or "—"
        lines.append(
            f"| `{r['case_id']}` | `{r['category']}` | **{status}** | `{r['intent']}` | {r['citations_count']} | {reason_text} |"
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
    cfg = settings or get_settings()
    store = vector_store or get_vector_store()
    llm = llm_service or LLMService(cfg)
    selected = cases or EVAL_DATASET

    results = [_run_case(c, db, store, llm) for c in selected]
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    fail_cats: Dict[str, int] = defaultdict(int)
    for r in results:
        if not r["passed"]:
            fail_cats[r["category"]] += 1

    metrics = {
        "pass_rate": round(passed / total, 4) if total else 0.0,
    }

    run = EvaluationRun(
        evaluation_type="simple_deterministic_suite",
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
            "llm_mode": run.llm_mode,
            "total_cases": run.total_cases,
            "passed_cases": run.passed_cases,
            "failed_cases": run.failed_cases,
            "metrics": run.metrics,
            "failure_categories": run.failure_categories,
            "case_results": run.case_results,
        }
        (reports_dir / "latest_eval_report.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        md_path = reports_dir / "latest_eval_report.md"
        md_path.write_text(_render_markdown(payload), encoding="utf-8")
        run.report_path = str(md_path)
        db.commit()
        db.refresh(run)

    return run
