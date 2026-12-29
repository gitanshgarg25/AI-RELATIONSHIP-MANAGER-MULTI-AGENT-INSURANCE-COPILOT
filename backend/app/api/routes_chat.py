"""Chat and conversation history endpoints powered by the single AI Insurance Assistant."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import verify_api_access
from app.database.session import get_db
from app.models.entities import Conversation, Customer, Message
from app.schemas.api_schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetailOut,
    ConversationOut,
)
from app.services.assistant_service import ask_insurance_assistant

router = APIRouter(prefix="/api/chat", tags=["AI Insurance Assistant"], dependencies=[Depends(verify_api_access)])


@router.post("", response_model=ChatResponse)
def send_chat_message(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    if payload.customer_id:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
        if not customer:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer '{payload.customer_id}' not found.",
            )

    convo = None
    if payload.conversation_id:
        convo = db.query(Conversation).filter(Conversation.id == payload.conversation_id).first()
    if not convo:
        title = payload.message.strip()[:72] + ("…" if len(payload.message.strip()) > 72 else "")
        convo = Conversation(
            customer_id=payload.customer_id,
            title=title or "Insurance Advisory Session",
            channel_mode=payload.channel_mode,
        )
        db.add(convo)
        db.commit()
        db.refresh(convo)
    elif payload.customer_id and not convo.customer_id:
        convo.customer_id = payload.customer_id
        db.commit()

    db.add(Message(conversation_id=convo.id, role="user", content=payload.message, mode="user"))
    db.commit()

    result = ask_insurance_assistant(
        db=db,
        message=payload.message,
        conversation_id=convo.id,
        customer_id=payload.customer_id or convo.customer_id,
    )

    assistant_msg = Message(
        conversation_id=convo.id,
        role="assistant",
        content=result["response"],
        agent_trace=[],
        citations=result["citations"],
        tool_calls=result["tools_used"],
        guardrail_report=result["support_check"],
        mode=result["mode"],
        requires_human_approval=bool(result["requires_review"]),
    )
    db.add(assistant_msg)
    convo.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)

    followup_draft = result.get("followup_draft")
    return ChatResponse(
        conversation_id=convo.id,
        message_id=assistant_msg.id,
        customer_id=convo.customer_id,
        response=result["response"],
        intent=result["intent"],
        mode=result["mode"],
        llm_provider=result["llm_provider"],
        extracted_context=result["extracted_context"],
        missing_information=result["missing_information"],
        agent_trace=[],
        citations=result["citations"],
        tool_calls=result["tools_used"],
        comparison_table=result["comparison_table"],
        sales_draft=followup_draft,
        guardrail_report={**result["support_check"], "warnings": result["warnings"]},
        requires_human_approval=bool(result["requires_review"]),
        approval_request_id=followup_draft.get("approval_request_id") if followup_draft else None,
    )


@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(customer_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Conversation)
    if customer_id:
        q = q.filter(Conversation.customer_id == customer_id)
    return q.order_by(Conversation.updated_at.desc()).limit(100).all()


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return convo
