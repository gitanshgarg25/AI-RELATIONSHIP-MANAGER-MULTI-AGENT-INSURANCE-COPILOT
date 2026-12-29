"""Section-aware document chunking with page and heading metadata."""

import re
from dataclasses import dataclass
from typing import List

from app.rag.extractor import ExtractedPage

_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|\d+(?:\.\d+)*[.)]\s+[A-Z][^\n]{2,90}|[A-Z][A-Z0-9 &/\-]{4,70}:?)$"
)


@dataclass
class DocumentChunk:
    chunk_id: str
    document_name: str
    title: str
    category: str
    page: int
    section: str
    text: str


def _detect_section(line: str, current_section: str) -> str:
    stripped = line.strip()
    if not stripped or len(stripped) > 100:
        return current_section
    if _HEADING_RE.match(stripped):
        return stripped.lstrip("#").strip().rstrip(":")
    return current_section


def chunk_pages(
    pages: List[ExtractedPage],
    document_name: str,
    title: str,
    category: str,
    doc_id_prefix: str,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
) -> List[DocumentChunk]:
    """Split extracted pages into overlapping, section-tagged chunks."""
    chunks: List[DocumentChunk] = []
    chunk_idx = 0
    current_section = "Overview"

    for page in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", page.text) if p.strip()]
        buffer = ""
        buffer_section = current_section

        for para in paragraphs:
            first_line = para.splitlines()[0]
            detected = _detect_section(first_line, current_section)
            if detected != current_section and buffer:
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id_prefix}_p{page.page_number}_c{chunk_idx}",
                        document_name=document_name,
                        title=title,
                        category=category,
                        page=page.page_number,
                        section=buffer_section,
                        text=buffer.strip(),
                    )
                )
                chunk_idx += 1
                buffer = ""
            current_section = detected
            buffer_section = current_section

            candidate = f"{buffer}\n\n{para}".strip() if buffer else para
            if len(candidate) <= chunk_size:
                buffer = candidate
            else:
                if buffer:
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"{doc_id_prefix}_p{page.page_number}_c{chunk_idx}",
                            document_name=document_name,
                            title=title,
                            category=category,
                            page=page.page_number,
                            section=buffer_section,
                            text=buffer.strip(),
                        )
                    )
                    chunk_idx += 1
                    overlap_tail = buffer[-chunk_overlap:].strip() if chunk_overlap > 0 else ""
                    buffer = f"{overlap_tail}\n\n{para}".strip() if overlap_tail else para
                else:
                    # Single paragraph exceeds chunk_size: slice cleanly on sentence/word boundaries
                    start = 0
                    step = max(chunk_size - chunk_overlap, 100)
                    while start < len(para):
                        end = min(start + chunk_size, len(para))
                        piece = para[start:end].strip()
                        if piece:
                            chunks.append(
                                DocumentChunk(
                                    chunk_id=f"{doc_id_prefix}_p{page.page_number}_c{chunk_idx}",
                                    document_name=document_name,
                                    title=title,
                                    category=category,
                                    page=page.page_number,
                                    section=buffer_section,
                                    text=piece,
                                )
                            )
                            chunk_idx += 1
                        if end >= len(para):
                            break
                        start += step
                    buffer = ""

        if buffer.strip():
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc_id_prefix}_p{page.page_number}_c{chunk_idx}",
                    document_name=document_name,
                    title=title,
                    category=category,
                    page=page.page_number,
                    section=buffer_section,
                    text=buffer.strip(),
                )
            )
            chunk_idx += 1

    return chunks
