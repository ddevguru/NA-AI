import os
from pathlib import Path
from typing import List, Optional

import pytesseract
from PIL import Image
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_student_or_admin
from app.models.entities import (
    AudioSegment,
    Conversation,
    Feedback,
    Lesson,
    LessonBlock,
    Message,
    SourceReference,
    Subject,
    User,
)
from app.schemas.common import (
    ConversationRenameRequest,
    FeedbackRequest,
    StudentChatRequest,
)
from app.services.embeddings.openai_embeddings import ConfigurationError
from app.services.generation.lesson_generator import generate_grounded_lesson
from app.services.voice.tts_service import (
    synthesize_lesson_audio_batch,
    transcribe_student_voice,
)

router = APIRouter(prefix="/student", tags=["Student Learning"])
settings = get_settings()


def _persist_lesson_and_audio(
    db: Session,
    conversation_id: Optional[int],
    subject_id: int,
    chapter_id: Optional[int],
    mode: str,
    lesson_schema,
    retrieved_chunks,
):
    lesson = Lesson(
        conversation_id=conversation_id,
        subject_id=subject_id,
        chapter_id=chapter_id,
        mode=mode,
        lesson_title=lesson_schema.lesson_title,
        schema_version=lesson_schema.schema_version,
        is_grounded=lesson_schema.is_grounded,
        validation_status="passed" if lesson_schema.is_grounded else "fallback",
        lesson_json=lesson_schema.model_dump(),
    )
    db.add(lesson)
    db.flush()

    # Generate all block audio files concurrently for fast response
    narrations = [(idx, blk.narration) for idx, blk in enumerate(lesson_schema.blocks)]
    audio_batch = synthesize_lesson_audio_batch(lesson.id, narrations)

    blocks_with_audio = []
    for order_idx, blk in enumerate(lesson_schema.blocks):
        lb = LessonBlock(
            lesson_id=lesson.id,
            block_key=blk.id,
            block_order=order_idx,
            block_type=blk.type,
            content_json=blk.model_dump(),
            narration_text=blk.narration,
            duration_estimate=blk.duration_estimate,
        )
        db.add(lb)
        db.flush()

        audio_meta = audio_batch[order_idx]
        seg = AudioSegment(
            lesson_id=lesson.id,
            block_id=lb.id,
            segment_index=0,
            storage_ref=audio_meta["storage_ref"],
            duration_seconds=audio_meta["duration_seconds"],
            alignment_json=audio_meta["alignment_json"],
            tts_model=audio_meta["tts_model"],
            tts_voice=audio_meta["tts_voice"],
        )
        db.add(seg)
        db.flush()

        for ref in blk.source_refs:
            db.add(
                SourceReference(
                    lesson_id=lesson.id,
                    source_id=ref.source_id,
                    block_key=blk.id,
                    citation_label=ref.citation_label,
                    page_number=ref.page_number,
                    timestamp_start=ref.timestamp_start,
                    relevance_score=retrieved_chunks[0].combined_score if retrieved_chunks else 0.0,
                )
            )

        blk_dict = blk.model_dump()
        blk_dict["audio_segment_id"] = seg.id if seg.storage_ref else None
        blk_dict["audio_duration_seconds"] = seg.duration_seconds
        blk_dict["alignment"] = seg.alignment_json
        blocks_with_audio.append(blk_dict)

    db.commit()
    return lesson, blocks_with_audio


@router.post("/chat")
def student_chat(
    payload: StudentChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    subj = db.query(Subject).filter(Subject.id == payload.subject_id, Subject.is_enabled.is_(True)).first()
    if not subj:
        raise HTTPException(
            status_code=403,
            detail="Selected subject is currently disabled or unavailable.",
        )

    if payload.conversation_id:
        conv = db.query(Conversation).filter(
            Conversation.id == payload.conversation_id,
            Conversation.user_id == current_user.id,
        ).first()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conv = Conversation(
            user_id=current_user.id,
            subject_id=payload.subject_id,
            class_id=payload.class_id,
            chapter_id=payload.chapter_id,
            title=payload.question[:80],
            mode=payload.mode,
        )
        db.add(conv)
        db.flush()

    recent_msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )

    student_msg = Message(
        conversation_id=conv.id,
        role="student",
        content=payload.question,
        mode=payload.mode,
    )
    db.add(student_msg)
    db.flush()

    try:
        res = generate_grounded_lesson(
            db=db,
            question=payload.question,
            subject_id=payload.subject_id,
            class_id=payload.class_id,
            chapter_id=payload.chapter_id,
            mode=payload.mode,
            recent_messages=recent_msgs,
            include_unpublished=False,
        )
        lesson, blocks_with_audio = _persist_lesson_and_audio(
            db=db,
            conversation_id=conv.id,
            subject_id=payload.subject_id,
            chapter_id=payload.chapter_id,
            mode=payload.mode,
            lesson_schema=res["lesson"],
            retrieved_chunks=res["retrieved_chunks"],
        )
    except ConfigurationError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc))

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=lesson.lesson_title,
        mode=payload.mode,
        lesson_id=lesson.id,
    )
    db.add(assistant_msg)
    db.commit()

    lesson_payload = lesson.lesson_json.copy()
    lesson_payload["id"] = lesson.id
    lesson_payload["blocks"] = blocks_with_audio

    return {
        "conversation_id": conv.id,
        "conversation_title": conv.title,
        "lesson": lesson_payload,
    }


@router.post("/lesson")
def generate_lesson_direct(
    payload: StudentChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    return student_chat(payload=payload, db=db, current_user=current_user)


@router.post("/image-question")
async def student_image_question(
    image: UploadFile = File(...),
    subject_id: int = Form(...),
    class_id: Optional[int] = Form(default=None),
    chapter_id: Optional[int] = Form(default=None),
    mode: str = Form(default="doubt"),
    conversation_id: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    """Extract a Biology question from an uploaded image via local Tesseract OCR and teach it."""
    if not image.filename or not image.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise HTTPException(status_code=400, detail="Please upload a valid PNG, JPG, or WEBP image.")

    temp_dir = settings.storage_path / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(image.filename).suffix or ".png"
    temp_path = temp_dir / f"img_q_{current_user.id}_{id(image)}{ext}"
    with open(temp_path, "wb") as f:
        f.write(await image.read())

    try:
        if os.path.exists(settings.TESSERACT_CMD):
            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        img = Image.open(temp_path)
        extracted_text = (pytesseract.image_to_string(img) or "").strip()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Image OCR failed: {exc}")
    finally:
        temp_path.unlink(missing_ok=True)

    if len(extracted_text) < 5:
        raise HTTPException(
            status_code=400,
            detail="Could not read clear text from the uploaded image. Please upload a clearer photo.",
        )

    payload = StudentChatRequest(
        conversation_id=conversation_id,
        subject_id=subject_id,
        class_id=class_id,
        chapter_id=chapter_id,
        mode=mode if mode in ("learn", "doubt", "revision") else "doubt",
        question=extracted_text,
    )
    result = student_chat(payload=payload, db=db, current_user=current_user)
    result["extracted_question"] = extracted_text
    return result


@router.post("/voice-input")
async def student_voice_input(
    audio: UploadFile = File(...),
    _=Depends(require_student_or_admin),
):
    temp_dir = settings.storage_path / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(audio.filename or "voice.webm").suffix or ".webm"
    temp_path = temp_dir / f"student_voice_{id(audio)}{ext}"
    with open(temp_path, "wb") as f:
        f.write(await audio.read())

    try:
        text = transcribe_student_voice(temp_path)
    except ConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    finally:
        temp_path.unlink(missing_ok=True)

    return {"transcript": text}


@router.get("/diagram/{source_id}/{diagram_id}")
def get_extracted_diagram(
    source_id: int,
    diagram_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    """Securely stream an extracted Biology diagram from an approved & published source."""
    from app.models.entities import KnowledgeSource

    source = db.query(KnowledgeSource).filter(
        KnowledgeSource.id == source_id,
        KnowledgeSource.is_deleted.is_(False),
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if not source.is_published and current_user.role.name != "admin":
        raise HTTPException(status_code=403, detail="Source is not published")

    diagrams = (source.metadata_json or {}).get("extracted_diagrams", [])
    match = next((d for d in diagrams if d.get("diagram_id") == diagram_id), None)
    if not match or not match.get("storage_ref"):
        raise HTTPException(status_code=404, detail="Diagram not found")

    path = Path(match["storage_ref"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Diagram image missing from storage")
    return FileResponse(path=str(path))


@router.get("/audio/{segment_id}")
def stream_audio_segment(
    segment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    seg = db.query(AudioSegment).filter(AudioSegment.id == segment_id).first()
    if not seg or not seg.storage_ref:
        raise HTTPException(status_code=404, detail="Audio segment not found")

    lesson = db.query(Lesson).filter(Lesson.id == seg.lesson_id).first()
    if lesson and lesson.conversation_id:
        conv = db.query(Conversation).filter(Conversation.id == lesson.conversation_id).first()
        if conv and conv.user_id != current_user.id and current_user.role.name != "admin":
            raise HTTPException(status_code=403, detail="Access denied")

    path = Path(seg.storage_ref)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file missing from private storage")
    media_type = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    return FileResponse(path=str(path), media_type=media_type, filename=f"narration_{segment_id}{path.suffix}")


@router.get("/conversations")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id, Conversation.is_archived.is_(False))
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "mode": c.mode,
            "subject_id": c.subject_id,
            "class_id": c.class_id,
            "chapter_id": c.chapter_id,
            "updated_at": c.updated_at,
        }
        for c in convs
    ]


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    out_messages = []
    for m in messages:
        lesson_data = None
        if m.lesson_id:
            lesson = db.query(Lesson).filter(Lesson.id == m.lesson_id).first()
            if lesson:
                lesson_data = lesson.lesson_json.copy()
                lesson_data["id"] = lesson.id
                segs = (
                    db.query(AudioSegment)
                    .filter(AudioSegment.lesson_id == lesson.id)
                    .all()
                )
                seg_by_block_id = {s.block_id: s for s in segs}
                blocks = []
                for lb in sorted(lesson.blocks, key=lambda b: b.block_order):
                    bdict = dict(lb.content_json)
                    seg = seg_by_block_id.get(lb.id)
                    bdict["audio_segment_id"] = seg.id if (seg and seg.storage_ref) else None
                    bdict["audio_duration_seconds"] = seg.duration_seconds if seg else lb.duration_estimate
                    bdict["alignment"] = seg.alignment_json if seg else []
                    blocks.append(bdict)
                lesson_data["blocks"] = blocks
        out_messages.append(
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "mode": m.mode,
                "lesson": lesson_data,
                "created_at": m.created_at,
            }
        )
    return {
        "id": conv.id,
        "title": conv.title,
        "mode": conv.mode,
        "subject_id": conv.subject_id,
        "class_id": conv.class_id,
        "chapter_id": conv.chapter_id,
        "messages": out_messages,
    }


@router.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: int,
    payload: ConversationRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.title = payload.title.strip()
    db.commit()
    return {"id": conv.id, "title": conv.title}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id,
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"status": "deleted", "conversation_id": conversation_id}


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_student_or_admin),
):
    if not db.query(Lesson).filter(Lesson.id == payload.lesson_id).first():
        raise HTTPException(status_code=404, detail="Lesson not found")
    fb = Feedback(
        user_id=current_user.id,
        lesson_id=payload.lesson_id,
        rating=payload.rating,
        is_helpful=payload.is_helpful,
        comment=payload.comment,
    )
    db.add(fb)
    db.commit()
    return {"status": "recorded", "id": fb.id}

