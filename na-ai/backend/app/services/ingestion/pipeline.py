from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, check_pgvector_available
from app.models.entities import (
    ContentChunk,
    KnowledgeSource,
    ProcessingJob,
    SourceVersion,
    TrainingLog,
)
from app.services.embeddings.openai_embeddings import generate_embeddings
from app.services.pdf.pdf_extractor import extract_pdf_content
from app.services.youtube.youtube_extractor import extract_youtube_transcript


def _log(
    db: Session,
    source_id: int,
    job_id: Optional[int],
    stage: str,
    message: str,
    level: str = "INFO",
    details: Optional[dict] = None,
):
    db.add(
        TrainingLog(
            job_id=job_id,
            source_id=source_id,
            level=level,
            stage=stage,
            message=message,
            details_json=details or {},
        )
    )
    db.commit()


def run_pdf_ingestion_job(source_id: int, version_id: int, job_id: int) -> None:
    """Background task to extract, OCR, chunk, embed, and index a PDF source."""
    db = SessionLocal()
    try:
        source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
        version = db.query(SourceVersion).filter(SourceVersion.id == version_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not source or not version or not job:
            return

        job.status = "Processing"
        job.started_at = datetime.now(timezone.utc)
        job.progress_percent = 10
        source.processing_status = "Extracting"
        db.commit()
        _log(db, source_id, job_id, "extract", f"Starting PDF extraction for '{source.title}' (pages: {version.page_range or 'all'}).")

        result = extract_pdf_content(
            pdf_path=version.storage_ref,
            source_id=source.id,
            page_range=version.page_range,
        )

        job.progress_percent = 45
        source.processing_status = "Embedding"
        db.commit()
        _log(
            db,
            source_id,
            job_id,
            "extract_complete",
            f"Extracted {len(result.chunks)} chunks from {len(result.processed_pages)} pages "
            f"(OCR pages: {len(result.ocr_pages)}, Diagrams: {len(result.extracted_diagrams)}).",
        )

        if not result.chunks:
            raise RuntimeError("No readable text or OCR content could be extracted from the PDF.")

        texts = [c.text_content for c in result.chunks]
        embeddings = generate_embeddings(texts)

        # Deactivate previous version chunks on reprocess/update
        db.query(ContentChunk).filter(
            ContentChunk.source_id == source.id,
            ContentChunk.version_id != version.id,
        ).update({"is_active": False})

        pgvector_ok = check_pgvector_available()
        chunk_rows = []
        for chunk, emb in zip(result.chunks, embeddings):
            chunk_rows.append(
                ContentChunk(
                    source_id=source.id,
                    version_id=version.id,
                    subject_id=source.subject_id,
                    class_id=source.class_id,
                    chapter_id=source.chapter_id,
                    topic_id=source.topic_id,
                    chunk_index=chunk.chunk_index,
                    content_type=chunk.content_type,
                    text_content=chunk.text_content,
                    page_number=chunk.page_number,
                    token_count=chunk.token_count,
                    metadata_json=chunk.metadata_json,
                    embedding_json=emb,
                    search_tsv=func.to_tsvector("english", chunk.text_content),
                    is_active=True,
                )
            )
        db.add_all(chunk_rows)
        if pgvector_ok:
            db.flush()
            for row, emb in zip(chunk_rows, embeddings):
                emb_str = "[" + ",".join(f"{x:.8f}" for x in emb) + "]"
                db.execute(
                    text("UPDATE na_ai_content_chunks SET embedding = :vec WHERE id = :cid"),
                    {"vec": emb_str, "cid": row.id},
                )

        source.metadata_json = {
            **(source.metadata_json or {}),
            "total_pages": result.total_pages,
            "processed_pages": result.processed_pages,
            "ocr_pages": result.ocr_pages,
            "extracted_diagrams": result.extracted_diagrams,
            "chunk_count": len(result.chunks),
        }
        source.processing_status = "Review Required"
        job.status = "Review Required"
        job.progress_percent = 100
        job.completed_at = datetime.now(timezone.utc)
        job.stats_json = {
            "chunks": len(result.chunks),
            "ocr_pages": len(result.ocr_pages),
            "diagrams": len(result.extracted_diagrams),
        }
        db.commit()
        _log(db, source_id, job_id, "complete", "PDF indexing complete. Ready for administrator review.")

    except Exception as exc:
        db.rollback()
        source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if source:
            source.processing_status = "Failed"
        if job:
            job.status = "Failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
        db.commit()
        _log(db, source_id, job_id, "error", f"PDF ingestion failed: {exc}", level="ERROR")
    finally:
        db.close()


def run_youtube_ingestion_job(source_id: int, version_id: int, job_id: int) -> None:
    """Background task to extract YouTube transcript, chunk with timestamps, embed, and index."""
    db = SessionLocal()
    try:
        source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
        version = db.query(SourceVersion).filter(SourceVersion.id == version_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not source or not version or not job:
            return

        job.status = "Processing"
        job.started_at = datetime.now(timezone.utc)
        job.progress_percent = 15
        source.processing_status = "Transcribing"
        db.commit()
        _log(db, source_id, job_id, "transcribe", f"Extracting YouTube transcript for {source.source_url}")

        yt_result = extract_youtube_transcript(
            youtube_url=source.source_url,
            custom_title=source.title,
        )
        if source.title.startswith("YouTube Video") or not source.title.strip():
            source.title = yt_result.title

        job.progress_percent = 55
        source.processing_status = "Embedding"
        db.commit()
        _log(
            db,
            source_id,
            job_id,
            "transcribe_complete",
            f"Extracted {len(yt_result.chunks)} timestamped segments via {yt_result.transcription_method}.",
        )

        texts = [c.text_content for c in yt_result.chunks]
        embeddings = generate_embeddings(texts)

        db.query(ContentChunk).filter(
            ContentChunk.source_id == source.id,
            ContentChunk.version_id != version.id,
        ).update({"is_active": False})

        pgvector_ok = check_pgvector_available()
        yt_rows = []
        for chunk, emb in zip(yt_result.chunks, embeddings):
            yt_rows.append(
                ContentChunk(
                    source_id=source.id,
                    version_id=version.id,
                    subject_id=source.subject_id,
                    class_id=source.class_id,
                    chapter_id=source.chapter_id,
                    topic_id=source.topic_id,
                    chunk_index=chunk.chunk_index,
                    content_type="transcript",
                    text_content=chunk.text_content,
                    timestamp_start=chunk.timestamp_start,
                    timestamp_end=chunk.timestamp_end,
                    token_count=chunk.token_count,
                    metadata_json={"method": yt_result.transcription_method},
                    embedding_json=emb,
                    search_tsv=func.to_tsvector("english", chunk.text_content),
                    is_active=True,
                )
            )
        db.add_all(yt_rows)
        if pgvector_ok:
            db.flush()
            for row, emb in zip(yt_rows, embeddings):
                emb_str = "[" + ",".join(f"{x:.8f}" for x in emb) + "]"
                db.execute(
                    text("UPDATE na_ai_content_chunks SET embedding = :vec WHERE id = :cid"),
                    {"vec": emb_str, "cid": row.id},
                )

        source.metadata_json = {
            **(source.metadata_json or {}),
            **yt_result.metadata_json,
            "chunk_count": len(yt_result.chunks),
        }
        source.processing_status = "Review Required"
        job.status = "Review Required"
        job.progress_percent = 100
        job.completed_at = datetime.now(timezone.utc)
        job.stats_json = {
            "chunks": len(yt_result.chunks),
            "method": yt_result.transcription_method,
            "duration_seconds": yt_result.duration_seconds,
        }
        db.commit()
        _log(db, source_id, job_id, "complete", "YouTube indexing complete. Ready for administrator review.")

    except Exception as exc:
        db.rollback()
        source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if source:
            source.processing_status = "Failed"
        if job:
            job.status = "Failed"
            job.error_message = str(exc)
            job.completed_at = datetime.now(timezone.utc)
        db.commit()
        _log(db, source_id, job_id, "error", f"YouTube ingestion failed: {exc}", level="ERROR")
    finally:
        db.close()

