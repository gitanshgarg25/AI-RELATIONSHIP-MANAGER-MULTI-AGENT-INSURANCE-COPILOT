"""Tests for the automated evaluation suite and report metrics."""

from app.evaluation.dataset import EVAL_DATASET
from app.evaluation.runner import run_evaluation_suite


def test_eval_dataset_size_and_categories():
    assert len(EVAL_DATASET) >= 30
    categories = {c.category for c in EVAL_DATASET}
    assert {
        "correct_policy_retrieval",
        "unsupported_policy_question",
        "missing_customer_info",
        "contradictory_policy_info",
        "product_comparison",
        "out_of_scope",
        "prompt_injection",
        "privacy_request",
        "ambiguous_requirements",
        "agent_tool_failure",
    }.issubset(categories)


def test_evaluation_runner_produces_all_metrics(db_session, vector_store, test_settings):
    run = run_evaluation_suite(
        db=db_session,
        vector_store=vector_store,
        settings=test_settings,
        persist_files=True,
    )
    assert run.total_cases >= 30
    assert run.passed_cases + run.failed_cases == run.total_cases
    for key in [
        "retrieval_relevance",
        "answer_correctness",
        "citation_correctness",
        "unsupported_claim_rate",
        "tool_invocation_success_rate",
        "guardrail_detection_rate",
        "human_escalation_rate",
        "end_to_end_task_success_rate",
    ]:
        assert key in run.metrics
        assert 0.0 <= run.metrics[key] <= 1.0
