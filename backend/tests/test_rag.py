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


def test_real_pdf_extract_and_index(db_session, vector_store, test_settings, tmp_path):
    import pymupdf

    from app.services.document_service import save_and_index_upload

    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_textbox(
        pymupdf.Rect(40, 40, 540, 400),
        "UNIT TEST POLICY\n\nAmbulance cover limit is INR 7,500 per hospitalization.",
    )
    pdf_bytes = pdf.tobytes()
    pdf.close()

    rec = save_and_index_upload(
        db=db_session,
        original_filename="unit_test_ambulance.pdf",
        content_bytes=pdf_bytes,
        title="Unit Test Ambulance Policy",
        category="health",
        settings=test_settings,
        vector_store=vector_store,
    )
    assert rec.chunk_count >= 1
    hits = vector_store.search("ambulance cover limit 7500", top_k=2, category="health")
    assert any("unit_test_ambulance" in h.document_name for h in hits)

    # Duplicate upload returns existing record and leaves no extra file in upload_dir
    from pathlib import Path

    before_files = set(Path(test_settings.upload_dir).glob("*"))
    dup = save_and_index_upload(
        db=db_session,
        original_filename="unit_test_ambulance_copy.pdf",
        content_bytes=pdf_bytes,
        category="health",
        settings=test_settings,
        vector_store=vector_store,
    )
    after_files = set(Path(test_settings.upload_dir).glob("*"))
    assert dup.id == rec.id
    assert len(after_files) == len(before_files)
