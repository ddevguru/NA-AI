from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin, require_student_or_admin
from app.models.entities import AcademicClass, Chapter, Subject, Topic
from app.schemas.common import (
    ChapterCreate,
    ChapterOut,
    ClassCreate,
    ClassOut,
    SubjectCreate,
    SubjectOut,
    SubjectUpdate,
)

router = APIRouter(tags=["Subjects & Curriculum"])


# ---- Admin Endpoints ----

@router.get("/admin/subjects", response_model=List[SubjectOut])
def admin_list_subjects(
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    return db.query(Subject).order_by(Subject.display_order, Subject.id).all()


@router.post("/admin/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def admin_create_subject(
    payload: SubjectCreate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if db.query(Subject).filter(Subject.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail="Subject slug already exists")
    subj = Subject(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        is_enabled=payload.is_enabled,
        ai_config=payload.ai_config,
    )
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return subj


@router.put("/admin/subjects/{subject_id}", response_model=SubjectOut)
def admin_update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Subject not found")
    if payload.name is not None:
        subj.name = payload.name
    if payload.description is not None:
        subj.description = payload.description
    if payload.is_enabled is not None:
        subj.is_enabled = payload.is_enabled
    if payload.ai_config is not None:
        subj.ai_config = payload.ai_config
    db.commit()
    db.refresh(subj)
    return subj


@router.get("/admin/classes", response_model=List[ClassOut])
def admin_list_classes(
    subject_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    q = db.query(AcademicClass)
    if subject_id is not None:
        q = q.filter(AcademicClass.subject_id == subject_id)
    return q.order_by(AcademicClass.display_order, AcademicClass.id).all()


@router.post("/admin/classes", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
def admin_create_class(
    payload: ClassCreate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if not db.query(Subject).filter(Subject.id == payload.subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found")
    cls = AcademicClass(**payload.model_dump())
    db.add(cls)
    db.commit()
    db.refresh(cls)
    return cls


@router.get("/admin/chapters", response_model=List[ChapterOut])
def admin_list_chapters(
    subject_id: Optional[int] = Query(default=None),
    class_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    q = db.query(Chapter)
    if subject_id is not None:
        q = q.filter(Chapter.subject_id == subject_id)
    if class_id is not None:
        q = q.filter(Chapter.class_id == class_id)
    return q.order_by(Chapter.chapter_number, Chapter.id).all()


@router.post("/admin/chapters", response_model=ChapterOut, status_code=status.HTTP_201_CREATED)
def admin_create_chapter(
    payload: ChapterCreate,
    db: Session = Depends(get_db),
    _=Depends(require_admin),
):
    if not db.query(Subject).filter(Subject.id == payload.subject_id).first():
        raise HTTPException(status_code=404, detail="Subject not found")
    if not db.query(AcademicClass).filter(AcademicClass.id == payload.class_id).first():
        raise HTTPException(status_code=404, detail="Class not found")
    ch = Chapter(**payload.model_dump())
    db.add(ch)
    db.commit()
    db.refresh(ch)
    return ch


# ---- Student Read-Only Curriculum Endpoints ----

@router.get("/student/curriculum/subjects", response_model=List[SubjectOut])
def student_list_enabled_subjects(
    db: Session = Depends(get_db),
    _=Depends(require_student_or_admin),
):
    return (
        db.query(Subject)
        .filter(Subject.is_enabled.is_(True))
        .order_by(Subject.display_order, Subject.id)
        .all()
    )


@router.get("/student/curriculum/classes", response_model=List[ClassOut])
def student_list_classes(
    subject_id: int = Query(...),
    db: Session = Depends(get_db),
    _=Depends(require_student_or_admin),
):
    subj = db.query(Subject).filter(Subject.id == subject_id, Subject.is_enabled.is_(True)).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Enabled subject not found")
    return (
        db.query(AcademicClass)
        .filter(AcademicClass.subject_id == subject_id, AcademicClass.is_enabled.is_(True))
        .order_by(AcademicClass.display_order, AcademicClass.id)
        .all()
    )


@router.get("/student/curriculum/chapters", response_model=List[ChapterOut])
def student_list_chapters(
    subject_id: int = Query(...),
    class_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _=Depends(require_student_or_admin),
):
    subj = db.query(Subject).filter(Subject.id == subject_id, Subject.is_enabled.is_(True)).first()
    if not subj:
        raise HTTPException(status_code=404, detail="Enabled subject not found")
    q = db.query(Chapter).filter(Chapter.subject_id == subject_id, Chapter.is_enabled.is_(True))
    if class_id is not None:
        q = q.filter(Chapter.class_id == class_id)
    return q.order_by(Chapter.chapter_number, Chapter.id).all()

