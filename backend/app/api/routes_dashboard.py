"""Live database-backed dashboard summary endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import verify_api_access
from app.config.settings import get_settings
from app.database.session import get_db
from app.models.entities import (
    ApprovalRequest,
    Conversation,
    Customer,
    DocumentRecord,
    EvaluationRun,
    Product,
)
from app.rag.vector_store import get_vector_store
from app.schemas.api_schemas import DashboardSummaryOut

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"], dependencies=[Depends(verify_api_access)])


@router.get("/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(db: Session = Depends(get_db)):
    settings = get_settings()
    store = get_vector_store()
    latest_eval = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).first()
    recent_approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.status == "pending")
        .order_by(ApprovalRequest.created_at.desc())
        .limit(5)
        .all()
    )

    return DashboardSummaryOut(
        total_customers=db.query(Customer).count(),
        total_conversations=db.query(Conversation).count(),
        pending_approvals=db.query(ApprovalRequest).filter(ApprovalRequest.status == "pending").count(),
        total_approvals=db.query(ApprovalRequest).count(),
        documents_indexed=db.query(DocumentRecord).count(),
        total_products=db.query(Product).count(),
        llm_mode="demonstration" if settings.is_demo_mode else f"live_llm:{settings.effective_llm_provider}",
        embedding_provider=store.embedder.provider_name,
        vector_store_backend=store.backend,
        latest_evaluation=(
            {
                "id": latest_eval.id,
                "evaluation_type": latest_eval.evaluation_type,
                "llm_mode": latest_eval.llm_mode,
                "total_cases": latest_eval.total_cases,
                "passed_cases": latest_eval.passed_cases,
                "failed_cases": latest_eval.failed_cases,
                "metrics": latest_eval.metrics,
                "created_at": latest_eval.created_at.isoformat() if latest_eval.created_at else None,
            }
            if latest_eval
            else None
        ),
        recent_approvals=[
            {
                "id": a.id,
                "title": a.title,
                "request_type": a.request_type,
                "priority": a.priority,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in recent_approvals
        ],
        disclaimer=(
            "Portfolio demonstration using fictional insurance products, policy documents, and synthetic customers. "
            "Not integrated with InsuranceDekho or any real insurer system."
        ),
    )
