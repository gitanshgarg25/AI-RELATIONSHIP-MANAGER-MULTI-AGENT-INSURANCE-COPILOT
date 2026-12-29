"""End-to-end multi-turn workflow test: memory -> recommendation -> follow-up draft -> human approval."""

from app.graph.workflow import run_copilot_workflow
from app.models.entities import ApprovalRequest, Conversation, Customer
from app.services.approval_service import process_approval_action


def test_full_end_to_end_relationship_workflow(db_session, vector_store):
    cust = Customer(full_name="E2E Demo Client", consent_to_store_memory=True, is_synthetic=True)
    db_session.add(cust)
    db_session.commit()
    db_session.refresh(cust)

    convo = Conversation(customer_id=cust.id, title="E2E Health Session", channel_mode="rm_copilot")
    db_session.add(convo)
    db_session.commit()
    db_session.refresh(convo)

    # Turn 1: Supply profile details + ask for recommendation
    s1 = run_copilot_workflow(
        db=db_session,
        user_message="I am 34 years old in Mumbai, non-smoker, family of 3, looking for 10 lakh health cover under budget 30000. Recommend a plan.",
        conversation_id=convo.id,
        customer_id=cust.id,
        vector_store=vector_store,
    )
    assert s1["intent"] == "recommendation_request"
    assert s1["sales_draft"] is not None
    assert s1["sales_draft"]["sent_externally"] is False
    assert s1["requires_human_approval"] is True
    assert s1["approval_request_id"] is not None

    # Verify long-term memory persisted
    db_session.refresh(cust)
    assert cust.age == 34
    assert cust.city == "Mumbai"
    assert cust.family_size == 3

    # Turn 2: Human RM approves the generated draft
    req = db_session.query(ApprovalRequest).filter(ApprovalRequest.id == s1["approval_request_id"]).first()
    assert req is not None and req.status == "pending"
    approved = process_approval_action(
        db_session,
        approval_id=req.id,
        action="approve",
        reviewed_by="E2E Reviewer",
        reviewer_comments="Verified citations and disclaimers.",
    )
    assert approved.status == "approved"
