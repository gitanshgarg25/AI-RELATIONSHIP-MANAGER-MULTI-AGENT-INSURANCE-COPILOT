"""FastAPI application entrypoint for AI Insurance Assistant – Relationship Manager Copilot."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    routes_approvals,
    routes_chat,
    routes_customers,
    routes_dashboard,
    routes_documents,
    routes_evaluation,
    routes_products,
)
from app.config.logging_config import configure_logging, get_logger
from app.config.settings import get_settings
from app.database.seed import seed_database_and_rag
from app.database.session import SessionLocal, init_db

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting AI Relationship Manager backend")
    init_db()
    if settings.seed_demo_data:
        db = SessionLocal()
        try:
            seed_database_and_rag(db, settings=settings)
        finally:
            db.close()
    yield
    logger.info("Shutting down AI Relationship Manager backend")


app = FastAPI(
    title="AI Insurance Assistant — Relationship Manager Copilot",
    version="2.0.0",
    description=(
        "Single-assistant insurance relationship manager application built with FastAPI, "
        "ChromaDB RAG, SQLAlchemy/SQLite, tool calling, and Streamlit using fictional demonstration data."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(
        "Unhandled server exception",
        extra={"extra_fields": {"path": request.url.path, "method": request.method}},
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs."},
    )


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": app.version,
        "llm_mode": "demonstration" if settings.is_demo_mode else f"live_llm:{settings.effective_llm_provider}",
        "embedding_provider": settings.embedding_provider,
        "vector_store_backend": settings.vector_store_backend,
    }


app.include_router(routes_dashboard.router)
app.include_router(routes_chat.router)
app.include_router(routes_customers.router)
app.include_router(routes_products.router)
app.include_router(routes_documents.router)
app.include_router(routes_approvals.router)
app.include_router(routes_evaluation.router)
