from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base, check_pgvector_available, engine
from app.core.security import get_password_hash
from app.models.entities import (
    AcademicClass,
    Chapter,
    Role,
    Subject,
    SystemSetting,
    Topic,
    User,
)

settings = get_settings()


def init_db_schema() -> None:
    """Create all 19 tables and configure pgvector column/index when available."""
    pgvector_ok = check_pgvector_available()
    Base.metadata.create_all(bind=engine)

    if pgvector_ok:
        dims = settings.EMBEDDING_DIMENSIONS
        with engine.connect() as conn:
            conn.execute(
                text(
                    f"ALTER TABLE na_ai_content_chunks "
                    f"ADD COLUMN IF NOT EXISTS embedding vector({dims});"
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw "
                    "ON na_ai_content_chunks USING hnsw (embedding vector_cosine_ops);"
                )
            )
            conn.commit()


def seed_initial_data(db: Session) -> None:
    """Seed roles, default admin/student users, subjects (Biology enabled only), classes, chapters, and settings."""
    # 1. Roles
    admin_role = db.query(Role).filter(Role.name == "admin").first()
    if not admin_role:
        admin_role = Role(name="admin", description="Indraprastha NEET Academy Administrator")
        db.add(admin_role)

    student_role = db.query(Role).filter(Role.name == "student").first()
    if not student_role:
        student_role = Role(name="student", description="NEET Student")
        db.add(student_role)
    db.flush()

    # 2. Default Users (Admin & Demo Student)
    if not db.query(User).filter(User.email == "admin@indraprasthaneet.ac.in").first():
        db.add(
            User(
                email="admin@indraprasthaneet.ac.in",
                full_name="Academy Administrator",
                hashed_password=get_password_hash("Admin@NA2026!"),
                role_id=admin_role.id,
                is_active=True,
            )
        )

    if not db.query(User).filter(User.email == "student@indraprasthaneet.ac.in").first():
        db.add(
            User(
                email="student@indraprasthaneet.ac.in",
                full_name="Aarav Sharma (NEET)",
                hashed_password=get_password_hash("Student@NA2026!"),
                role_id=student_role.id,
                is_active=True,
            )
        )

    # 3. Subjects: Biology enabled, Physics & Chemistry disabled
    subjects_seed = [
        {
            "name": "Biology",
            "slug": "biology",
            "description": "Botany & Zoology for NEET UG — NCERT & Academy Modules",
            "is_enabled": True,
            "display_order": 1,
            "ai_config": {
                "teaching_focus": [
                    "scientific_diagrams",
                    "biological_processes",
                    "definitions",
                    "labelled_structures",
                ],
                "strict_grounding": True,
                "citation_required": True,
            },
        },
        {
            "name": "Physics",
            "slug": "physics",
            "description": "Mechanics, Electrodynamics, Optics & Modern Physics (Coming Soon)",
            "is_enabled": False,
            "display_order": 2,
            "ai_config": {
                "teaching_focus": [
                    "formula_derivations",
                    "graphs",
                    "mathematical_equations",
                    "stepwise_numerical_solutions",
                ],
                "strict_grounding": True,
            },
        },
        {
            "name": "Chemistry",
            "slug": "chemistry",
            "description": "Physical, Organic & Inorganic Chemistry (Coming Soon)",
            "is_enabled": False,
            "display_order": 3,
            "ai_config": {
                "teaching_focus": [
                    "chemical_equations",
                    "reaction_mechanisms",
                    "molecular_structures",
                    "numerical_solutions",
                ],
                "strict_grounding": True,
            },
        },
    ]

    bio_subject = None
    for sdata in subjects_seed:
        subj = db.query(Subject).filter(Subject.slug == sdata["slug"]).first()
        if not subj:
            subj = Subject(**sdata)
            db.add(subj)
            db.flush()
        if sdata["slug"] == "biology":
            bio_subject = subj

    # 4. Classes for Biology
    class_11 = (
        db.query(AcademicClass)
        .filter(AcademicClass.subject_id == bio_subject.id, AcademicClass.name == "Class 11")
        .first()
    )
    if not class_11:
        class_11 = AcademicClass(
            subject_id=bio_subject.id,
            name="Class 11",
            description="NCERT Class 11 Biology & Botany/Zoology Foundation",
            is_enabled=True,
            display_order=1,
        )
        db.add(class_11)
        db.flush()

    class_12 = (
        db.query(AcademicClass)
        .filter(AcademicClass.subject_id == bio_subject.id, AcademicClass.name == "Class 12")
        .first()
    )
    if not class_12:
        class_12 = AcademicClass(
            subject_id=bio_subject.id,
            name="Class 12",
            description="NCERT Class 12 Biology & Genetics/Ecology",
            is_enabled=True,
            display_order=2,
        )
        db.add(class_12)
        db.flush()

    # 5. Chapters for Class 11 Biology (Only Chapter 1 enabled initially)
    chapters_seed = [
        (1, "The Living World", "Characteristics of living organisms, taxonomy, systematics, binomial nomenclature", True),
        (2, "Biological Classification", "Five kingdom classification, Monera, Protista, Fungi, Viruses", False),
        (13, "Photosynthesis in Higher Plants", "Chloroplast, light reaction, Calvin cycle, C3 & C4 pathways", False),
    ]
    for num, cname, cdesc, c_enabled in chapters_seed:
        ch = (
            db.query(Chapter)
            .filter(Chapter.class_id == class_11.id, Chapter.chapter_number == num)
            .first()
        )
        if not ch:
            ch = Chapter(
                subject_id=bio_subject.id,
                class_id=class_11.id,
                chapter_number=num,
                name=cname,
                description=cdesc,
                is_enabled=c_enabled,
            )
            db.add(ch)
            db.flush()
            if num == 1:
                for idx, tname in enumerate(
                    [
                        "What is Living?",
                        "Diversity in the Living World",
                        "Taxonomic Categories",
                        "Taxonomical Aids",
                    ],
                    start=1,
                ):
                    db.add(Topic(chapter_id=ch.id, name=tname, display_order=idx))

    # 6. Default System Settings
    default_settings = [
        (
            "ai_configuration",
            {
                "ai_provider": settings.AI_PROVIDER,
                "embedding_model": settings.LOCAL_EMBEDDING_MODEL,
                "embedding_dimensions": settings.EMBEDDING_DIMENSIONS,
                "ollama_model": settings.OLLAMA_MODEL,
                "tts_engine": "local-sapi5",
                "chunk_size_tokens": settings.CHUNK_SIZE_TOKENS,
                "chunk_overlap_tokens": settings.CHUNK_OVERLAP_TOKENS,
                "rag_top_k": settings.RAG_TOP_K,
                "rag_min_similarity": settings.RAG_MIN_SIMILARITY,
                "strict_grounding": True,
            },
            "Self-hosted local AI, RAG, and offline TTS parameters",
        ),
        (
            "academy_profile",
            {
                "academy_name": "Indraprastha NEET Academy",
                "platform_name": "NA AI",
                "missing_info_message": (
                    "I could not find this information in the currently available "
                    "Indraprastha NEET Academy study material."
                ),
            },
            "Academy branding and fallback response settings",
        ),
    ]
    for key, val, desc in default_settings:
        if not db.query(SystemSetting).filter(SystemSetting.key == key).first():
            db.add(SystemSetting(key=key, value_json=val, description=desc))

    db.commit()

    # 7. Auto-import Chapter 1 bundle on Render if not yet imported (even if stuck/partial uploads exist)
    import json
    import os
    import re
    from datetime import datetime, timezone
    from pathlib import Path
    from sqlalchemy import func
    from app.models.entities import ContentChunk, KnowledgeSource, ProcessingJob, SourceVersion
    from app.services.embeddings.openai_embeddings import generate_embeddings

    bundle_path = Path(__file__).resolve().parents[2] / "seed_ch1_bundle.json"
    if os.environ.get("RENDER") and bundle_path.exists():
        # Rename any legacy source titles containing 'Allen' to Indraprastha Academy branding
        for legacy_src in db.query(KnowledgeSource).filter(KnowledgeSource.title.ilike("%allen%")).all():
            legacy_src.title = re.sub(r"\ballen\b", "Academy", legacy_src.title, flags=re.IGNORECASE)
        # Restore any bundle-seeded sources that were accidentally set to Failed on reprocess
        db.query(KnowledgeSource).filter(
            KnowledgeSource.is_published.is_(True),
            KnowledgeSource.processing_status == "Failed",
        ).update({"processing_status": "Published"}, synchronize_session=False)
        # Mark any orphaned pre-restart Extracting/Processing jobs as Failed
        db.query(KnowledgeSource).filter(
            KnowledgeSource.processing_status.in_(["Extracting", "Processing", "Queued", "Transcribing", "Embedding"])
        ).update({"processing_status": "Failed"}, synchronize_session=False)
        db.query(ProcessingJob).filter(
            ProcessingJob.status.in_(["Processing", "Queued"])
        ).update({"status": "Failed", "error_message": "Interrupted by server restart"}, synchronize_session=False)
        db.commit()

        already_seeded = db.query(KnowledgeSource).filter(
            KnowledgeSource.title == "The Living World — New NCERT 2027 (Ch 1)",
            KnowledgeSource.is_deleted.is_(False),
        ).first()
        if not already_seeded:
            admin_user = db.query(User).filter(User.email == "admin@indraprasthaneet.ac.in").first()
            bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
            for item in bundle:
                if db.query(KnowledgeSource).filter(
                    KnowledgeSource.title == item["title"], KnowledgeSource.is_deleted.is_(False)
                ).first():
                    continue
                src = KnowledgeSource(
                    title=item["title"],
                    source_type=item.get("source_type", "pdf"),
                    subject_id=bio_subject.id,
                    class_id=class_11.id,
                    chapter_id=item.get("chapter_id", 1),
                    description=item.get("description"),
                    tags=item.get("tags", []),
                    source_url=item.get("source_url"),
                    current_version_number=1,
                    processing_status="Published",
                    is_published=True,
                    published_at=datetime.now(timezone.utc),
                    created_by=admin_user.id if admin_user else None,
                )
                db.add(src)
                db.flush()
                ver = SourceVersion(
                    source_id=src.id,
                    version_number=1,
                    version_label="v1.0",
                    is_active=True,
                    created_by=admin_user.id if admin_user else None,
                )
                db.add(ver)
                db.flush()
                src.current_version_id = ver.id

                raw_chunks = item.get("chunks", [])
                texts = [c["text_content"] for c in raw_chunks if c.get("text_content")]
                embeddings = generate_embeddings(texts)
                rows = [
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
                    for idx, (c, emb) in enumerate(zip(raw_chunks, embeddings))
                ]
                db.add_all(rows)
            db.commit()

