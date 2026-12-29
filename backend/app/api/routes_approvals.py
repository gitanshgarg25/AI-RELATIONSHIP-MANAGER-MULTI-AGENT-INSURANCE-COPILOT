"""Human-in-the-loop approval queue and follow-up draft endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import require_rm_role, verify_api_access
from app.database.session import get_db
from app.models.entities import ApprovalRequest, FollowUpDraft
from app.schemas.api_schemas import ApprovalActionRequest, ApprovalOut, FollowUpDraftOut
from app.services.approval_service import process_approval_action

router = APIRouter(prefix="/api/approvals", tags=["Human Review Centre"], dependencies=[Depends(verify_api_access)])


@router.get("", response_model=List[ApprovalOut])
def list_approvals(status_filter: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ApprovalRequest)
    if status_filter and status_filter in {"pending", "approved", "rejected", "edited_and_approved"}:
        q = q.filter(ApprovalRequest.status == status_filter)
    return q.order_by(ApprovalRequest.created_at.desc()).all()


@router.get("/drafts", response_model=List[FollowUpDraftOut])
def list_followup_drafts(db: Session = Depends(get_db)):
    return db.query(FollowUpDraft).order_by(FollowUpDraft.created_at.desc()).limit(100).all()


@router.get("/{approval_id}", response_model=ApprovalOut)
def get_approval(approval_id: str, db: Session = Depends(get_db)):
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    return req


@router.post("/{approval_id}/action", response_model=ApprovalOut)
def act_on_approval(
    approval_id: str,
    payload: ApprovalActionRequest,
    _role: str = Depends(require_rm_role),
    db: Session = Depends(get_db),
):
    try:
        updated = process_approval_action(
            db=db,
            approval_id=approval_id,
            action=payload.action,
            reviewed_by=payload.reviewed_by,
            reviewer_comments=payload.reviewer_comments,
            edited_content=payload.edited_content,
        )
        return updated
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
