"""Safe document text extraction for PDF (PyMuPDF) and UTF-8 text files."""

from dataclasses import dataclass
from pathlib import Path
from typing import List

from app.config.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ExtractedPage:
    page_number: int
    text: str


class DocumentExtractionError(ValueError):
    """Raised when a document cannot be safely validated or extracted."""


def validate_file_safety(file_path: Path, max_size_bytes: int, allowed_extensions: List[str]) -> str:
    """Validate file existence, extension, size, and PDF magic header."""
    if not file_path.exists() or not file_path.is_file():
        raise DocumentExtractionError(f"File not found: {file_path.name}")

    ext = file_path.suffix.lower()
    if ext not in [e.lower() for e in allowed_extensions]:
        raise DocumentExtractionError(
            f"Unsupported file type '{ext}'. Allowed types: {', '.join(allowed_extensions)}"
        )

    size = file_path.stat().st_size
    if size == 0:
        raise DocumentExtractionError("Uploaded file is empty.")
    if size > max_size_bytes:
        raise DocumentExtractionError(
            f"File exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB."
        )

    if ext == ".pdf":
        with file_path.open("rb") as fh:
            header = fh.read(5)
        if header != b"%PDF-":
            raise DocumentExtractionError("Invalid PDF file signature.")

    return ext


def extract_pages(
    file_path: Path, max_size_bytes: int = 10 * 1024 * 1024, allowed_extensions: List[str] | None = None
) -> List[ExtractedPage]:
    """Extract page-level text from a validated PDF or TXT file."""
    allowed = allowed_extensions or [".pdf", ".txt"]
    ext = validate_file_safety(file_path, max_size_bytes, allowed)

    if ext == ".txt":
        try:
            raw_text = file_path.read_text(encoding="utf-8", errors="strict")
        except UnicodeDecodeError:
            raw_text = file_path.read_text(encoding="utf-8", errors="replace")
        cleaned = raw_text.strip()
        if not cleaned:
            raise DocumentExtractionError("Text document contains no readable content.")
        # Split long text files on explicit page breaks if present
        parts = [p.strip() for p in cleaned.split("\f") if p.strip()]
        return [ExtractedPage(page_number=i + 1, text=part) for i, part in enumerate(parts)]

    # PDF extraction via PyMuPDF (fitz)
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise DocumentExtractionError("PyMuPDF (fitz) is required for PDF extraction.") from exc

    pages: List[ExtractedPage] = []
    try:
        with fitz.open(str(file_path)) as pdf:
            if pdf.is_encrypted:
                raise DocumentExtractionError("Encrypted/password-protected PDFs are not supported.")
            for idx, page in enumerate(pdf):
                text = (page.get_text("text") or "").strip()
                if text:
                    pages.append(ExtractedPage(page_number=idx + 1, text=text))
    except DocumentExtractionError:
        raise
    except Exception as exc:
        logger.exception("PDF extraction failed", extra={"extra_fields": {"file": file_path.name}})
        raise DocumentExtractionError(f"Failed to parse PDF document: {exc}") from exc

    if not pages:
        raise DocumentExtractionError("No selectable text found in PDF document.")
    return pages
