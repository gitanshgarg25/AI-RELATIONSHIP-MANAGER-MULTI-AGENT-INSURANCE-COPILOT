"""Tests for PDF/TXT extraction, chunking, vector search, and upload safety checks."""

import pytest

from app.rag.chunker import chunk_pages
from app.rag.extractor import DocumentExtractionError, ExtractedPage, validate_file_safety


def test_vector_store_retrieves_term_and_motor(vector_store):
    term_hits = vector_store.search("suicide clause 12 months 80 percent", top_k=3, category="term")
    assert term_hits
    assert any("pure_protect_term_policy" in h.document_name for h in term_hits)

    motor_hits = vector_store.search("zero depreciation add-on NCB discount", top_k=3, category="motor")
    assert motor_hits
    assert any("motor_comprehensive_policy" in h.document_name for h in motor_hits)


def test_chunk_pages_preserves_section_and_page():
    pages = [
        ExtractedPage(page_number=1, text="1. WAITING PERIODS\n\nInitial waiting period is 30 days.\n\n" + ("Policy clause text. " * 40)),
    ]
    chunks = chunk_pages(
        pages=pages,
        document_name="sample.pdf",
        title="Sample",
        category="health",
        doc_id_prefix="test123",
        chunk_size=250,
        chunk_overlap=50,
    )
    assert len(chunks) >= 2
    assert all(c.page == 1 and c.document_name == "sample.pdf" for c in chunks)
    assert "WAITING PERIODS" in chunks[0].section


def test_validate_file_safety_rejects_bad_pdf_and_ext(tmp_path):
    bad_ext = tmp_path / "script.exe"
    bad_ext.write_text("nope")
    with pytest.raises(DocumentExtractionError):
        validate_file_safety(bad_ext, 1024 * 1024, [".pdf", ".txt"])

    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_bytes(b"NOT_A_PDF_FILE")
    with pytest.raises(DocumentExtractionError):
        validate_file_safety(fake_pdf, 1024 * 1024, [".pdf", ".txt"])
