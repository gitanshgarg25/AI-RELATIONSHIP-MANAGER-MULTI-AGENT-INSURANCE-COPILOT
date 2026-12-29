"""RAG Policy Knowledge Base endpoints (upload, list, semantic search, delete)."""

from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_rm_role, verify_api_access
from app.database.session import get_db
from app.models.entities import DocumentRecord
from app.rag.extractor import DocumentExtractionError
from app.rag.vector_store import get_vector_store
from app.schemas.api_schemas import DocumentOut, DocumentSearchRequest, DocumentSearchResultOut
from app.services.document_service import save_and_index_upload

router = APIRouter(prefix="/api/documents", tags=["Policy Knowledge Base"], dependencies=[Depends(verify_api_access)])


@router.get("", response_model=List[DocumentOut])
def list_documents(db: Session = Depends(get_db)):
    return db.query(DocumentRecord).order_by(DocumentRecord.indexed_at.desc()).all()


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    category: str = Form(default="general"),
    is_synthetic: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        record = save_and_index_upload(
            db=db,
            original_filename=file.filename or "upload.txt",
            content_bytes=content,
            title=title,
            category=category,
            is_synthetic=is_synthetic,
        )
        return record
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Document indexing failed: {exc}")


@router.post("/search", response_model=List[DocumentSearchResultOut])
def search_documents(payload: DocumentSearchRequest):
    store = get_vector_store()
    hits = store.search(
        query=payload.query,
        top_k=payload.top_k,
        category=payload.category if payload.category in {"health", "term", "motor", "general"} else None,
    )
    return [DocumentSearchResultOut(**h.to_dict()) for h in hits]


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: str,
    _role: str = Depends(require_rm_role),
    db: Session = Depends(get_db),
):
    doc = db.query(DocumentRecord).filter(DocumentRecord.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    store = get_vector_store()
    store.delete_document(doc.filename)
    storage = Path(doc.storage_path)
    if storage.exists() and "uploads" in str(storage):
        storage.unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
