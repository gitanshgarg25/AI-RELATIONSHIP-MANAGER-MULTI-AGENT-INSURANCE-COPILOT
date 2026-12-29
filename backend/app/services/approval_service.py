"""Human-in-the-loop approval lifecycle service."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.entities import ApprovalRequest, AuditLog, FollowUpDraft


def process_approval_action(
    db: Session,
    approval_id: str,
    action: str,
    reviewed_by: str,
    reviewer_comments: Optional[str] = None,
    edited_content: Optional[str] = None,
) -> ApprovalRequest:
    """Apply an RM approve / reject / edit_and_approve decision atomically."""
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req:
        raise LookupError(f"Approval request '{approval_id}' not found.")

    if action == "approve":
        req.status = "approved"
    elif action == "reject":
        req.status = "rejected"
    elif action == "edit_and_approve":
        if not edited_content or not edited_content.strip():
            raise ValueError("edited_content is required when action is 'edit_and_approve'.")
        req.edited_content = edited_content.strip()
        req.status = "edited_and_approved"
    else:
        raise ValueError(f"Unsupported approval action '{action}'.")

    req.reviewer_comments = reviewer_comments
    req.reviewed_by = reviewed_by
    req.reviewed_at = datetime.now(timezone.utc)

    # Sync linked FollowUpDraft status (never auto-send externally)
    if req.followup_draft_id:
        draft = db.query(FollowUpDraft).filter(FollowUpDraft.id == req.followup_draft_id).first()
        if draft:
            if req.status == "rejected":
                draft.status = "rejected"
            else:
                draft.status = "approved_ready_to_send"
                if req.edited_content:
                    draft.body = req.edited_content
            draft.sent_externally = False
            draft.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            actor=reviewed_by,
            action=f"approval_{req.status}",
            entity_type="approval_request",
            entity_id=req.id,
            details={"request_type": req.request_type, "has_edit": bool(req.edited_content)},
        )
    )
    db.commit()
    db.refresh(req)
    return req
