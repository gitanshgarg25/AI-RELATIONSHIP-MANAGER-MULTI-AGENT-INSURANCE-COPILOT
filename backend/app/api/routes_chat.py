"""Chat and conversation history endpoints powered by LangGraph."""

from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import verify_api_access
from app.database.session import get_db
from app.graph.workflow import run_copilot_workflow
from app.models.entities import Conversation, Customer, Message
from app.schemas.api_schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetailOut,
    ConversationOut,
)

router = APIRouter(prefix="/api/chat", tags=["AI Copilot Chat"], dependencies=[Depends(verify_api_access)])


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

    user_msg = Message(
        conversation_id=convo.id,
        role="user",
        content=payload.message,
        mode="user",
    )
    db.add(user_msg)
    db.commit()

    state = run_copilot_workflow(
        db=db,
        user_message=payload.message,
        conversation_id=convo.id,
        customer_id=payload.customer_id or convo.customer_id,
        channel_mode=payload.channel_mode,
        save_memory_consent=payload.save_memory_consent,
    )

    assistant_msg = Message(
        conversation_id=convo.id,
        role="assistant",
        content=state.get("final_response", ""),
        agent_trace=state.get("agent_trace", []),
        citations=state.get("citations", []),
        tool_calls=state.get("tool_calls", []),
        guardrail_report=state.get("guardrail_report", {}),
        mode=state.get("mode", "demonstration"),
        requires_human_approval=bool(state.get("requires_human_approval", False)),
    )
    db.add(assistant_msg)
    convo.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)

    return ChatResponse(
        conversation_id=convo.id,
        message_id=assistant_msg.id,
        customer_id=convo.customer_id,
        response=state.get("final_response", ""),
        intent=state.get("intent", "unknown"),
        mode=state.get("mode", "demonstration"),
        llm_provider=state.get("llm_provider", "demo"),
        extracted_context=state.get("extracted_context", {}),
        missing_information=state.get("missing_information", []),
        agent_trace=state.get("agent_trace", []),
        citations=state.get("citations", []),
        tool_calls=state.get("tool_calls", []),
        comparison_table=state.get("comparison_table", []),
        sales_draft=state.get("sales_draft"),
        guardrail_report=state.get("guardrail_report", {}),
        requires_human_approval=bool(state.get("requires_human_approval", False)),
        approval_request_id=state.get("approval_request_id"),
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
