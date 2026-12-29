"""Tests for human-in-the-loop approval lifecycle."""

import pytest

from app.models.entities import ApprovalRequest, FollowUpDraft
from app.services.approval_service import process_approval_action


def test_approval_edit_approve_and_reject(db_session):
    draft = FollowUpDraft(
        customer_id="cust_ananya_sharma",
        subject="Approval Test Draft",
        body="Original draft body.",
        channel="email",
        status="draft_pending_approval",
        sent_externally=False,
    )
    db_session.add(draft)
    db_session.flush()

    req = ApprovalRequest(
        request_type="followup_draft",
        priority="medium",
        status="pending",
        title="Approve Draft Test",
        followup_draft_id=draft.id,
        draft_content=draft.body,
        agent_reasoning_summary="Testing approval workflow.",
    )
    db_session.add(req)
    db_session.commit()

    updated = process_approval_action(
        db_session,
        approval_id=req.id,
        action="edit_and_approve",
        reviewed_by="Senior RM",
        reviewer_comments="Adjusted tone.",
        edited_content="Edited and approved body text.",
    )
    assert updated.status == "edited_and_approved"
    assert updated.edited_content == "Edited and approved body text."
    db_session.refresh(draft)
    assert draft.status == "approved_ready_to_send"
    assert draft.sent_externally is False  # Never auto-sent!

    with pytest.raises(ValueError):
        process_approval_action(db_session, req.id, "edit_and_approve", "RM", edited_content="")
