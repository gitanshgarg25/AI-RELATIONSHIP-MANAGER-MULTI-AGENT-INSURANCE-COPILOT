"""End-to-end workflow test: customer details -> follow-up draft -> human approval."""

from app.models.entities import ApprovalRequest, Conversation, Customer
from app.services.approval_service import process_approval_action
from app.services.assistant_service import ask_insurance_assistant


def test_end_to_end_customer_to_draft_approval(db_session, vector_store):
    cust = Customer(full_name="E2E Demo Client", is_synthetic=True)
    db_session.add(cust)
    db_session.commit()
    db_session.refresh(cust)

    convo = Conversation(customer_id=cust.id, title="E2E Health Session", channel_mode="rm_copilot")
    db_session.add(convo)
    db_session.commit()
    db_session.refresh(convo)

    # Turn 1: Assistant saves customer details and generates comparison
    t1 = ask_insurance_assistant(
        db=db_session,
        message="I am 34 years old in Mumbai, family of 3, looking for 10 lakh health cover under budget 30000. Recommend a plan.",
        conversation_id=convo.id,
        customer_id=cust.id,
        vector_store=vector_store,
    )
    assert t1["intent"] == "recommendation"
    assert len(t1["comparison_table"]) >= 5

    db_session.refresh(cust)
    assert cust.age == 34
    assert cust.city == "Mumbai"
    assert cust.family_size == 3

    # Turn 2: Assistant drafts follow-up message requiring human review
    t2 = ask_insurance_assistant(
        db=db_session,
        message="Draft a follow-up email with these health options.",
        conversation_id=convo.id,
        customer_id=cust.id,
        vector_store=vector_store,
    )
    assert t2["followup_draft"] is not None
    assert t2["followup_draft"]["sent_externally"] is False
    approval_id = t2["followup_draft"]["approval_request_id"]

    req = db_session.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    assert req is not None and req.status == "pending"

    approved = process_approval_action(
        db_session,
        approval_id=req.id,
        action="approve",
        reviewed_by="E2E Reviewer",
        reviewer_comments="Checked wording.",
    )
    assert approved.status == "approved"
