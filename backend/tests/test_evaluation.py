"""Tests for the simplified 18-case evaluation suite."""

from app.evaluation.dataset import EVAL_DATASET
from app.evaluation.runner import run_evaluation_suite


def test_eval_dataset_size_and_categories():
    assert 15 <= len(EVAL_DATASET) <= 20
    categories = {c.category for c in EVAL_DATASET}
    assert {
        "document_retrieval",
        "no_supporting_info",
        "product_comparison",
        "invalid_input",
        "missing_customer_details",
        "tool_failure",
        "unsupported_claims_and_safety",
    }.issubset(categories)


def test_evaluation_runner_writes_report(db_session, vector_store, test_settings):
    run = run_evaluation_suite(
        db=db_session,
        vector_store=vector_store,
        settings=test_settings,
        persist_files=True,
    )
    assert run.total_cases == len(EVAL_DATASET)
    assert run.passed_cases + run.failed_cases == run.total_cases
    assert "pass_rate" in run.metrics
    assert 0.0 <= run.metrics["pass_rate"] <= 1.0
