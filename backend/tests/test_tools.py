"""Unit tests for the 5 simplified Python tools."""

from app.tools.insurance_tools import (
    compare_products,
    create_followup_draft,
    get_product_details,
    save_customer_details,
    search_policy_documents,
)


def test_search_policy_documents(vector_store):
    res = search_policy_documents(
        "pre-existing disease waiting period Shield Plus", top_k=3, category="health", vector_store=vector_store
    )
    assert res["success"] is True
    assert res["data"]["total_found"] >= 1
    assert any("shield_plus" in p["document_name"] for p in res["data"]["passages"])


def test_get_product_details_success_and_missing(db_session):
    ok = get_product_details(db_session, "health_shield_plus")
    assert ok["success"] is True
    assert ok["data"]["waiting_period_ped_months"] == 36

    missing = get_product_details(db_session, "non_existent_product")
    assert missing["success"] is False
    assert "not found" in missing["error"].lower()


def test_compare_products_flags_missing_fields(db_session):
    res = compare_products(db_session, ["health_shield_plus", "health_family_prime"])
    assert res["success"] is True
    assert len(res["data"]["comparison_table"]) > 5
    assert "DemoShield Family Prime" in res["data"]["missing_information"]


def test_compare_products_validation_error(db_session):
    res = compare_products(db_session, ["only_one"])
    assert res["success"] is False


def test_save_customer_details(db_session):
    saved = save_customer_details(
        db_session,
        {
            "full_name": "Tool Test Customer",
            "age": 31,
            "city": "Jaipur",
            "preferred_category": "term",
            "notes": "Interested in INR 1 Cr cover",
        },
    )
    assert saved["success"] is True
    assert saved["data"]["customer_id"]
    assert "city" in saved["data"]["updated_fields"]


def test_create_followup_draft_queues_review(db_session):
    res = create_followup_draft(
        db_session,
        {
            "customer_id": "cust_ananya_sharma",
            "subject": "Test Follow-up Draft",
            "body": "Hello Ananya, here is your synthetic policy comparison for review.",
            "channel": "email",
            "next_steps": ["Confirm call slot"],
        },
    )
    assert res["success"] is True
    assert res["data"]["sent_externally"] is False
    assert res["data"]["approval_request_id"]
