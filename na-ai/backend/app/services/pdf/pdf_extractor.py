import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz  # PyMuPDF
import pytesseract
from PIL import Image

from app.core.config import get_settings


@dataclass
class ExtractedChunk:
    chunk_index: int
    content_type: str  # text | table | ocr | diagram_caption
    text_content: str
    page_number: Optional[int] = None
    token_count: int = 0
    metadata_json: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PDFExtractionResult:
    total_pages: int
    processed_pages: List[int]
    ocr_pages: List[int]
    extracted_diagrams: List[Dict[str, Any]]
    chunks: List[ExtractedChunk]
    document_metadata: Dict[str, Any]


def parse_page_range(page_range: Optional[str], total_pages: int) -> List[int]:
    """Parse 1-based page range like '1-35' or '1-5,8,10-12' into 0-based page indices."""
    if not page_range or not page_range.strip():
        return list(range(total_pages))

    indices: List[int] = []
    for part in page_range.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start = max(1, int(start_s.strip()))
            end = min(total_pages, int(end_s.strip()))
            if start <= end:
                indices.extend(range(start - 1, end))
        else:
            p = int(part)
            if 1 <= p <= total_pages:
                indices.append(p - 1)
    # deduplicate preserving order
    seen = set()
    return [x for x in indices if not (x in seen or seen.add(x))]


def estimate_tokens(text: str) -> int:
    return max(1, int(len(text.split()) * 1.3))


def clean_text(raw: str) -> str:
    text = re.sub(r"[ \t]+", " ", raw)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_page_text(
    text: str,
    page_number: int,
    content_type: str,
    max_tokens: int,
    overlap_tokens: int,
    starting_index: int,
) -> List[ExtractedChunk]:
    """Split text along paragraph/sentence boundaries instead of blindly slicing characters."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: List[ExtractedChunk] = []
    current_parts: List[str] = []
    current_tokens = 0
    idx = starting_index

    for para in paragraphs:
        p_tokens = estimate_tokens(para)
        if p_tokens > max_tokens:
            # Split long paragraph by sentences
            sentences = re.split(r"(?<=[.!?])\s+", para)
            for sent in sentences:
                s_tok = estimate_tokens(sent)
                if current_tokens + s_tok > max_tokens and current_parts:
                    joined = "\n\n".join(current_parts)
                    chunks.append(
                        ExtractedChunk(
                            chunk_index=idx,
                            content_type=content_type,
                            text_content=joined,
                            page_number=page_number,
                            token_count=estimate_tokens(joined),
                        )
                    )
                    idx += 1
                    # Keep overlap from tail
                    overlap_text = current_parts[-1] if overlap_tokens > 0 else ""
                    current_parts = [overlap_text] if overlap_text else []
                    current_tokens = estimate_tokens(overlap_text) if overlap_text else 0
                current_parts.append(sent)
                current_tokens += s_tok
        else:
            if current_tokens + p_tokens > max_tokens and current_parts:
                joined = "\n\n".join(current_parts)
                chunks.append(
                    ExtractedChunk(
                        chunk_index=idx,
                        content_type=content_type,
                        text_content=joined,
                        page_number=page_number,
                        token_count=estimate_tokens(joined),
                    )
                )
                idx += 1
                overlap_text = current_parts[-1] if overlap_tokens > 0 else ""
                current_parts = [overlap_text] if overlap_text else []
                current_tokens = estimate_tokens(overlap_text) if overlap_text else 0
            current_parts.append(para)
            current_tokens += p_tokens

    if current_parts:
        joined = "\n\n".join(current_parts)
        if joined.strip():
            chunks.append(
                ExtractedChunk(
                    chunk_index=idx,
                    content_type=content_type,
                    text_content=joined,
                    page_number=page_number,
                    token_count=estimate_tokens(joined),
                )
            )
    return chunks


def extract_pdf_content(
    pdf_path: str,
    source_id: int,
    page_range: Optional[str] = None,
    chunk_size_tokens: Optional[int] = None,
    chunk_overlap_tokens: Optional[int] = None,
) -> PDFExtractionResult:
    settings = get_settings()
    max_tokens = chunk_size_tokens or settings.CHUNK_SIZE_TOKENS
    overlap_tokens = chunk_overlap_tokens or settings.CHUNK_OVERLAP_TOKENS

    if os.path.exists(settings.TESSERACT_CMD):
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    page_indices = parse_page_range(page_range, total_pages)

    diagrams_dir = settings.storage_path / "diagrams" / f"source_{source_id}"
    diagrams_dir.mkdir(parents=True, exist_ok=True)

    all_chunks: List[ExtractedChunk] = []
    ocr_pages: List[int] = []
    processed_pages: List[int] = []
    extracted_diagrams: List[Dict[str, Any]] = []
    chunk_counter = 0

    for p_idx in page_indices:
        page_num = p_idx + 1
        processed_pages.append(page_num)
        page = doc[p_idx]

        raw_text = clean_text(page.get_text("text") or "")
        content_type = "text"

        # Detect scanned page and run OCR if text is minimal
        if len(raw_text) < 40:
            try:
                pix = page.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                ocr_text = clean_text(pytesseract.image_to_string(img))
                if len(ocr_text) > len(raw_text):
                    raw_text = ocr_text
                    content_type = "ocr"
                    ocr_pages.append(page_num)
            except Exception:
                pass

        if raw_text:
            page_chunks = chunk_page_text(
                text=raw_text,
                page_number=page_num,
                content_type=content_type,
                max_tokens=max_tokens,
                overlap_tokens=overlap_tokens,
                starting_index=chunk_counter,
            )
            all_chunks.extend(page_chunks)
            chunk_counter += len(page_chunks)

        # Extract tables if available
        try:
            tables = page.find_tables()
            for t_idx, table in enumerate(tables.tables):
                rows = table.extract()
                if rows and len(rows) >= 2:
                    table_lines = [" | ".join(str(c or "").strip() for c in row) for row in rows]
                    table_text = f"Table (Page {page_num}):\n" + "\n".join(table_lines)
                    all_chunks.append(
                        ExtractedChunk(
                            chunk_index=chunk_counter,
                            content_type="table",
                            text_content=table_text,
                            page_number=page_num,
                            token_count=estimate_tokens(table_text),
                            metadata_json={"table_index": t_idx},
                        )
                    )
                    chunk_counter += 1
        except Exception:
            pass

        # Extract meaningful educational diagrams (skip tiny icons/logos < 140px)
        try:
            images = page.get_images(full=True)
            for img_idx, img_info in enumerate(images):
                xref = img_info[0]
                base_image = doc.extract_image(xref)
                w = base_image.get("width", 0)
                h = base_image.get("height", 0)
                if w >= 140 and h >= 140:
                    ext = base_image.get("ext", "png")
                    diag_filename = f"page_{page_num}_diag_{img_idx}.{ext}"
                    diag_path = diagrams_dir / diag_filename
                    with open(diag_path, "wb") as f:
                        f.write(base_image["image"])
                    extracted_diagrams.append(
                        {
                            "diagram_id": f"pdf_{source_id}_p{page_num}_d{img_idx}",
                            "page_number": page_num,
                            "width": w,
                            "height": h,
                            "storage_ref": str(diag_path),
                        }
                    )
        except Exception:
            pass

    meta = dict(doc.metadata or {})
    meta["total_pages"] = total_pages
    meta["processed_page_count"] = len(processed_pages)
    doc.close()

    return PDFExtractionResult(
        total_pages=total_pages,
        processed_pages=processed_pages,
        ocr_pages=ocr_pages,
        extracted_diagrams=extracted_diagrams,
        chunks=all_chunks,
        document_metadata=meta,
    )

