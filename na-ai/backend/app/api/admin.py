import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_admin
from app.models.entities import (
    AcademicClass,
    Chapter,
    ContentChunk,
    KnowledgeSource,
    ProcessingJob,
    SourceVersion,
    Subject,
    SystemSetting,
    TrainingLog,
    User,
)
from app.schemas.common import (
    AdminAITestRequest,
    KnowledgeSourceOut,
    ProcessingJobOut,
    TrainingLogOut,
    YouTubeUploadRequest,
)
from app.services.embeddings.openai_embeddings import ConfigurationError
from app.services.generation.lesson_generator import generate_grounded_lesson
from app.services.ingestion.pipeline import run_pdf_ingestion_job, run_youtube_ingestion_job
from app.services.youtube.youtube_extractor import (
    YouTubeValidationError,
    fetch_youtube_metadata,
    validate_and_extract_video_id,
)

router = APIRouter(prefix="/admin", tags=["Admin Knowledge Management"])
settings = get_settings()


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _=Depends(require_admin)):
    total_sources = db.query(KnowledgeSource).filter(KnowledgeSource.is_deleted.is_(False)).count()
    published_sources = (
        db.query(KnowledgeSource)
        .filter(KnowledgeSource.is_deleted.is_(False), KnowledgeSource.is_published.is_(True))
        .count()
    )
    active_chunks = db.query(ContentChunk).filter(ContentChunk.is_active.is_(True)).count()
    pending_review = (
        db.query(KnowledgeSource)
        .filter(
            KnowledgeSource.is_deleted.is_(False),
            KnowledgeSource.processing_status == "Review Required",
        )
        .count()
    )
    failed_jobs = db.query(ProcessingJob).filter(ProcessingJob.status == "Failed").count()
    enabled_subjects = db.query(Subject).filter(Subject.is_enabled.is_(True)).count()
    return {
        "total_sources": total_sources,
        "published_sources": published_sources,
        "active_chunks": active_chunks,
        "pending_review": pending_review,
        "failed_jobs": failed_jobs,
        "enabled_subjects": enabled_subjects,
    }


@router.post("/sources/pdf", response_model=KnowledgeSourceOut, status_code=status.HTTP_201_CREATED)
async def upload_pdf_source(
    background_tasks: BackgroundTasks,
    subject_id: int = Form(...),
    class_id: int = Form(...),
    chapter_id: int = Form(...),
    topic_id: Optional[int] = Form(default=None),
    title: str = Form(...),
    description: Optional[str] = Form(default=None),
    version_label: str = Form(default="v1.0"),
    page_range: Optional[str] = Form(default=None),
    tags: str = Form(default="[]"),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    if not db.query(Subject).filter(Subject.id == subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found.")
    if not db.query(AcademicClass).filter(AcademicClass.id == class_id).first():
        raise HTTPException(status_code=404, detail="Class not found.")
    if not db.query(Chapter).filter(Chapter.id == chapter_id).first():
        raise HTTPException(status_code=404, detail="Chapter not found.")

    try:
        parsed_tags = json.loads(tags) if tags.strip().startswith("[") else [t.strip() for t in tags.split(",") if t.strip()]
    except Exception:
        parsed_tags = []

    raw_bytes = await file.read()
    max_bytes = settings.MAX_PDF_SIZE_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"PDF exceeds maximum allowed size of {settings.MAX_PDF_SIZE_MB} MB.",
        )
    if not raw_bytes.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF binary.")

    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    source = KnowledgeSource(
        title=title.strip(),
        source_type="pdf",
        subject_id=subject_id,
        class_id=class_id,
        chapter_id=chapter_id,
        topic_id=topic_id,
        description=description,
        tags=parsed_tags,
        current_version_number=1,
        processing_status="Queued",
        is_published=False,
        metadata_json={"original_filename": file.filename, "page_range": page_range},
        created_by=current_user.id,
    )
    db.add(source)
    db.flush()

    pdf_dir = settings.storage_path / "pdfs" / f"source_{source.id}"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = pdf_dir / "v1.pdf"
    with open(pdf_path, "wb") as f:
        f.write(raw_bytes)

    version = SourceVersion(
        source_id=source.id,
        version_number=1,
        version_label=version_label,
        storage_ref=str(pdf_path),
        file_hash=file_hash,
        page_range=page_range,
        is_active=True,
        created_by=current_user.id,
    )
    db.add(version)
    db.flush()

    source.storage_ref = str(pdf_path)
    source.current_version_id = version.id

    job = ProcessingJob(
        source_id=source.id,
        version_id=version.id,
        job_type="pdf_ingest",
        status="Queued",
        progress_percent=0,
    )
    db.add(job)
    db.commit()
    db.refresh(source)

    background_tasks.add_task(run_pdf_ingestion_job, source.id, version.id, job.id)
    return source


@router.post("/sources/youtube", response_model=KnowledgeSourceOut, status_code=status.HTTP_201_CREATED)
def upload_youtube_source(
    payload: YouTubeUploadRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    try:
        video_id = validate_and_extract_video_id(payload.youtube_url)
    except YouTubeValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    meta = fetch_youtube_metadata(video_id)
    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    resolved_title = payload.title.strip() if payload.title and payload.title.strip() else meta["title"]

    source = KnowledgeSource(
        title=resolved_title,
        source_type="youtube",
        subject_id=payload.subject_id,
        class_id=payload.class_id,
        chapter_id=payload.chapter_id,
        topic_id=payload.topic_id,
        description=payload.description,
        tags=payload.tags,
        source_url=canonical_url,
        current_version_number=1,
        processing_status="Queued",
        is_published=False,
        metadata_json={"video_id": video_id, **meta},
        created_by=current_user.id,
    )
    db.add(source)
    db.flush()

    version = SourceVersion(
        source_id=source.id,
        version_number=1,
        version_label="v1.0",
        metadata_json={"youtube_url": canonical_url, "video_id": video_id},
        is_active=True,
        created_by=current_user.id,
    )
    db.add(version)
    db.flush()
    source.current_version_id = version.id

    job = ProcessingJob(
        source_id=source.id,
        version_id=version.id,
        job_type="youtube_ingest",
        status="Queued",
        progress_percent=0,
    )
    db.add(job)
    db.commit()
    db.refresh(source)

    background_tasks.add_task(run_youtube_ingestion_job, source.id, version.id, job.id)
    return source


@router.get("/sources", response_model=List[KnowledgeSourceOut])
def list_sources(
    subject_id: Optional[int] = Query(default=None),
    chapter_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    q = db.query(KnowledgeSource).filter(KnowledgeSource.is_deleted.is_(False))
    if subject_id is not None:
        q = q.filter(KnowledgeSource.subject_id == subject_id)
    if chapter_id is not None:
        q = q.filter(KnowledgeSource.chapter_id == chapter_id)
    if search:
        q = q.filter(KnowledgeSource.title.ilike(f"%{search}%"))
    return q.order_by(KnowledgeSource.created_at.desc()).all()


@router.get("/sources/{source_id}")
def get_source_detail(source_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id, KnowledgeSource.is_deleted.is_(False)
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    versions = (
        db.query(SourceVersion)
        .filter(SourceVersion.source_id == source_id)
        .order_by(SourceVersion.version_number.desc())
        .all()
    )
    chunk_count = (
        db.query(ContentChunk)
        .filter(ContentChunk.source_id == source_id, ContentChunk.is_active.is_(True))
        .count()
    )
    return {
        "source": KnowledgeSourceOut.model_validate(source),
        "active_chunk_count": chunk_count,
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "version_label": v.version_label,
                "page_range": v.page_range,
                "is_active": v.is_active,
                "created_at": v.created_at,
            }
            for v in versions
        ],
    }


@router.put("/sources/{source_id}", response_model=KnowledgeSourceOut)
async def update_source_or_upload_new_version(
    source_id: int,
    background_tasks: BackgroundTasks,
    title: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    version_label: Optional[str] = Form(default=None),
    page_range: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id, KnowledgeSource.is_deleted.is_(False)
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    if title is not None:
        source.title = title.strip()
    if description is not None:
        source.description = description

    if file is not None and source.source_type == "pdf":
        raw_bytes = await file.read()
        if not raw_bytes.startswith(b"%PDF"):
            raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF.")
        next_num = source.current_version_number + 1
        pdf_dir = settings.storage_path / "pdfs" / f"source_{source.id}"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = pdf_dir / f"v{next_num}.pdf"
        with open(pdf_path, "wb") as f:
            f.write(raw_bytes)

        db.query(SourceVersion).filter(SourceVersion.source_id == source.id).update({"is_active": False})
        new_ver = SourceVersion(
            source_id=source.id,
            version_number=next_num,
            version_label=version_label or f"v{next_num}.0",
            storage_ref=str(pdf_path),
            file_hash=hashlib.sha256(raw_bytes).hexdigest(),
            page_range=page_range,
            is_active=True,
            created_by=current_user.id,
        )
        db.add(new_ver)
        db.flush()
        source.current_version_number = next_num
        source.current_version_id = new_ver.id
        source.storage_ref = str(pdf_path)
        source.processing_status = "Queued"
        source.is_published = False  # Require review before publishing new version

        job = ProcessingJob(
            source_id=source.id,
            version_id=new_ver.id,
            job_type="pdf_ingest",
            status="Queued",
        )
        db.add(job)
        db.commit()
        db.refresh(source)
        background_tasks.add_task(run_pdf_ingestion_job, source.id, new_ver.id, job.id)
        return source

    db.commit()
    db.refresh(source)
    return source


@router.post("/sources/{source_id}/rollback/{version_id}", response_model=KnowledgeSourceOut)
def rollback_source_version(
    source_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
    target_ver = db.query(SourceVersion).filter(
        SourceVersion.id == version_id, SourceVersion.source_id == source_id
    ).first()
    if not source or not target_ver:
        raise HTTPException(status_code=404, detail="Source or version not found")

    db.query(SourceVersion).filter(SourceVersion.source_id == source_id).update({"is_active": False})
    target_ver.is_active = True

    db.query(ContentChunk).filter(ContentChunk.source_id == source_id).update({"is_active": False})
    db.query(ContentChunk).filter(
        ContentChunk.source_id == source_id, ContentChunk.version_id == version_id
    ).update({"is_active": True})

    source.current_version_id = target_ver.id
    source.current_version_number = target_ver.version_number
    source.storage_ref = target_ver.storage_ref
    db.commit()
    db.refresh(source)
    return source


@router.post("/sources/{source_id}/reprocess", response_model=KnowledgeSourceOut)
def reprocess_source(
    source_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id, KnowledgeSource.is_deleted.is_(False)
    ).first()
    if not source or not source.current_version_id:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.source_type == "pdf" and (not source.storage_ref or not Path(source.storage_ref).exists()):
        raise HTTPException(
            status_code=400,
            detail="Pre-seeded bundle source is already indexed and published; no local PDF file to reprocess.",
        )

    source.processing_status = "Queued"
    job = ProcessingJob(
        source_id=source.id,
        version_id=source.current_version_id,
        job_type="reprocess",
        status="Queued",
    )
    db.add(job)
    db.commit()
    db.refresh(source)

    if source.source_type == "pdf":
        background_tasks.add_task(run_pdf_ingestion_job, source.id, source.current_version_id, job.id)
    else:
        background_tasks.add_task(run_youtube_ingestion_job, source.id, source.current_version_id, job.id)
    return source


@router.post("/sources/{source_id}/publish", response_model=KnowledgeSourceOut)
def publish_source(source_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id, KnowledgeSource.is_deleted.is_(False)
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.processing_status not in ("Review Required", "Approved", "Unpublished", "Published"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot publish source in '{source.processing_status}' state.",
        )
    source.is_published = True
    source.processing_status = "Published"
    source.published_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(source)
    return source


@router.post("/sources/{source_id}/unpublish", response_model=KnowledgeSourceOut)
def unpublish_source(source_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id, KnowledgeSource.is_deleted.is_(False)
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    source.is_published = False
    source.processing_status = "Unpublished"
    db.commit()
    db.refresh(source)
    return source


@router.delete("/sources/{source_id}")
def delete_source(source_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    source.is_deleted = True
    source.is_published = False
    source.processing_status = "Unpublished"
    # Deactivate all associated chunks & embeddings
    db.query(ContentChunk).filter(ContentChunk.source_id == source_id).update({"is_active": False})
    db.commit()
    return {"status": "deleted", "source_id": source_id}


@router.post("/sources/import-bundle")
def import_prechunked_bundle(
    sources: List[Dict[str, Any]] = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """Fast-import pre-extracted Chapter sources & chunks (ideal for cloud deployments)."""
    from app.services.embeddings.openai_embeddings import generate_embeddings

    imported = 0
    total_chunks = 0
    for item in sources:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        existing = db.query(KnowledgeSource).filter(
            KnowledgeSource.title == title, KnowledgeSource.is_deleted.is_(False)
        ).first()
        if existing:
            continue

        src = KnowledgeSource(
            title=title,
            source_type=item.get("source_type", "pdf"),
            subject_id=int(item.get("subject_id", 1)),
            class_id=int(item.get("class_id", 1)),
            chapter_id=int(item.get("chapter_id", 1)),
            description=item.get("description"),
            tags=item.get("tags", []),
            source_url=item.get("source_url"),
            current_version_number=1,
            processing_status="Published",
            is_published=True,
            published_at=datetime.now(timezone.utc),
            created_by=current_user.id,
        )
        db.add(src)
        db.flush()

        ver = SourceVersion(
            source_id=src.id,
            version_number=1,
            version_label="v1.0",
            is_active=True,
            created_by=current_user.id,
        )
        db.add(ver)
        db.flush()
        src.current_version_id = ver.id

        raw_chunks = item.get("chunks", [])
        texts = [c["text_content"] for c in raw_chunks if c.get("text_content")]
        embeddings = generate_embeddings(texts)
        rows = []
        for idx, (c, emb) in enumerate(zip(raw_chunks, embeddings)):
            rows.append(
                ContentChunk(
                    source_id=src.id,
                    version_id=ver.id,
                    subject_id=src.subject_id,
                    class_id=src.class_id,
                    chapter_id=src.chapter_id,
                    chunk_index=idx,
                    content_type=c.get("content_type", "text"),
                    text_content=c["text_content"],
                    page_number=c.get("page_number"),
                    timestamp_start=c.get("timestamp_start"),
                    timestamp_end=c.get("timestamp_end"),
                    token_count=c.get("token_count", 100),
                    embedding_json=emb,
                    search_tsv=func.to_tsvector("english", c["text_content"]),
                    is_active=True,
                )
            )
        db.add_all(rows)
        imported += 1
        total_chunks += len(rows)

    db.commit()
    return {"imported_sources": imported, "imported_chunks": total_chunks}


@router.get("/jobs", response_model=List[ProcessingJobOut])
def list_jobs(db: Session = Depends(get_db), _=Depends(require_admin)):
    return db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(100).all()


@router.get("/training-logs", response_model=List[TrainingLogOut])
def list_training_logs(
    source_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    q = db.query(TrainingLog)
    if source_id is not None:
        q = q.filter(TrainingLog.source_id == source_id)
    return q.order_by(TrainingLog.created_at.desc()).limit(200).all()


@router.post("/ai-test")
def admin_ai_testing_playground(
    payload: AdminAITestRequest,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    try:
        res = generate_grounded_lesson(
            db=db,
            question=payload.question,
            subject_id=payload.subject_id,
            class_id=payload.class_id,
            chapter_id=payload.chapter_id,
            mode=payload.mode,
            include_unpublished=payload.include_unpublished,
        )
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    lesson = res["lesson"]
    chunks = res["retrieved_chunks"]
    return {
        "lesson": lesson.model_dump(),
        "validation_warnings": res["validation_warnings"],
        "retrieved_sources": [
            {
                "chunk_id": c.chunk_id,
                "source_id": c.source_id,
                "source_title": c.source_title,
                "source_type": c.source_type,
                "citation_label": c.citation_label(),
                "vector_score": c.vector_score,
                "fts_score": c.fts_score,
                "combined_score": c.combined_score,
                "excerpt": c.text_content[:350],
            }
            for c in chunks
        ],
    }


@router.get("/settings")
def get_admin_settings(db: Session = Depends(get_db), _=Depends(require_admin)):
    rows = db.query(SystemSetting).all()
    return {r.key: r.value_json for r in rows}


@router.put("/settings/{key}")
def update_admin_setting(
    key: str,
    value: Dict[str, Any],
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if not row:
        row = SystemSetting(key=key, value_json=value)
        db.add(row)
    else:
        row.value_json = value
    db.commit()
    return {"key": key, "value_json": row.value_json}

