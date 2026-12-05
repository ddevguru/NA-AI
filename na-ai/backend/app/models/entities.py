from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


# 1. roles
class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)  # 'admin', 'student'
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="role")


# 2. users
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    role = relationship("Role", back_populates="users")
    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")


# 3. na_ai_subjects
class Subject(Base):
    __tablename__ = "na_ai_subjects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)  # Biology, Physics, Chemistry
    slug = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_enabled = Column(Boolean, default=False, nullable=False, index=True)
    ai_config = Column(JSONB, default=dict, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    classes = relationship("AcademicClass", back_populates="subject", cascade="all, delete-orphan")


# 4. na_ai_classes
class AcademicClass(Base):
    __tablename__ = "na_ai_classes"
    __table_args__ = (UniqueConstraint("subject_id", "name", name="uq_subject_class_name"),)

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)  # e.g., Class 11, Class 12, NEET Dropper
    description = Column(Text, nullable=True)
    is_enabled = Column(Boolean, default=True, nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    subject = relationship("Subject", back_populates="classes")
    chapters = relationship("Chapter", back_populates="academic_class", cascade="all, delete-orphan")


# 5. na_ai_chapters
class Chapter(Base):
    __tablename__ = "na_ai_chapters"
    __table_args__ = (UniqueConstraint("class_id", "chapter_number", "name", name="uq_class_chapter"),)

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("na_ai_classes.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_number = Column(Integer, nullable=False, default=1)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    is_enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    academic_class = relationship("AcademicClass", back_populates="chapters")
    topics = relationship("Topic", back_populates="chapter", cascade="all, delete-orphan")


# 6. na_ai_topics
class Topic(Base):
    __tablename__ = "na_ai_topics"

    id = Column(Integer, primary_key=True, index=True)
    chapter_id = Column(Integer, ForeignKey("na_ai_chapters.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    display_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    chapter = relationship("Chapter", back_populates="topics")


# 7. na_ai_knowledge_sources
class KnowledgeSource(Base):
    __tablename__ = "na_ai_knowledge_sources"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(500), nullable=False)
    source_type = Column(String(30), nullable=False, index=True)  # 'pdf' | 'youtube'
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="RESTRICT"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("na_ai_classes.id", ondelete="RESTRICT"), nullable=False, index=True)
    chapter_id = Column(Integer, ForeignKey("na_ai_chapters.id", ondelete="RESTRICT"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("na_ai_topics.id", ondelete="SET NULL"), nullable=True, index=True)

    description = Column(Text, nullable=True)
    tags = Column(JSONB, default=list, nullable=False)
    source_url = Column(String(1000), nullable=True)  # YouTube URL (validated)
    storage_ref = Column(String(1000), nullable=True)  # Private local/object storage key
    current_version_id = Column(Integer, nullable=True)
    current_version_number = Column(Integer, default=1, nullable=False)

    # Processing Status: Uploaded, Queued, Processing, Extracting, Transcribing,
    # Embedding, Review Required, Approved, Published, Failed, Unpublished
    processing_status = Column(String(50), default="Uploaded", nullable=False, index=True)
    is_published = Column(Boolean, default=False, nullable=False, index=True)
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    metadata_json = Column(JSONB, default=dict, nullable=False)

    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)

    versions = relationship("SourceVersion", back_populates="source", cascade="all, delete-orphan")
    chunks = relationship("ContentChunk", back_populates="source", cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="source", cascade="all, delete-orphan")


# 8. na_ai_source_versions
class SourceVersion(Base):
    __tablename__ = "na_ai_source_versions"
    __table_args__ = (UniqueConstraint("source_id", "version_number", name="uq_source_version"),)

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("na_ai_knowledge_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    version_label = Column(String(100), nullable=False, default="v1.0")
    storage_ref = Column(String(1000), nullable=True)
    file_hash = Column(String(128), nullable=True)
    page_range = Column(String(100), nullable=True)  # e.g., "1-35" for Chapter 1 only
    metadata_json = Column(JSONB, default=dict, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    source = relationship("KnowledgeSource", back_populates="versions")
    chunks = relationship("ContentChunk", back_populates="version", cascade="all, delete-orphan")


# 9. na_ai_content_chunks
class ContentChunk(Base):
    __tablename__ = "na_ai_content_chunks"
    __table_args__ = (
        Index("ix_chunks_filter_active", "subject_id", "class_id", "chapter_id", "is_active"),
        Index("ix_chunks_tsv", "search_tsv", postgresql_using="gin"),
    )

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("na_ai_knowledge_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("na_ai_source_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="CASCADE"), nullable=False)
    class_id = Column(Integer, ForeignKey("na_ai_classes.id", ondelete="CASCADE"), nullable=False)
    chapter_id = Column(Integer, ForeignKey("na_ai_chapters.id", ondelete="CASCADE"), nullable=False)
    topic_id = Column(Integer, ForeignKey("na_ai_topics.id", ondelete="SET NULL"), nullable=True)

    chunk_index = Column(Integer, nullable=False)
    content_type = Column(String(50), default="text", nullable=False)  # text, table, ocr, transcript, diagram_caption
    text_content = Column(Text, nullable=False)
    page_number = Column(Integer, nullable=True)
    timestamp_start = Column(Float, nullable=True)
    timestamp_end = Column(Float, nullable=True)
    token_count = Column(Integer, default=0, nullable=False)
    metadata_json = Column(JSONB, default=dict, nullable=False)

    # Portable embedding storage (JSONB float array) + optional pgvector column managed by migration
    embedding_json = Column(JSONB, nullable=True)
    search_tsv = Column(TSVECTOR, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    source = relationship("KnowledgeSource", back_populates="chunks")
    version = relationship("SourceVersion", back_populates="chunks")


# 10. na_ai_processing_jobs
class ProcessingJob(Base):
    __tablename__ = "na_ai_processing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("na_ai_knowledge_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id = Column(Integer, ForeignKey("na_ai_source_versions.id", ondelete="CASCADE"), nullable=True)
    job_type = Column(String(50), nullable=False)  # pdf_ingest, youtube_ingest, reprocess
    status = Column(String(50), default="Queued", nullable=False, index=True)
    progress_percent = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
    stats_json = Column(JSONB, default=dict, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    source = relationship("KnowledgeSource", back_populates="jobs")
    logs = relationship("TrainingLog", back_populates="job", cascade="all, delete-orphan")


# 11. na_ai_training_logs
class TrainingLog(Base):
    __tablename__ = "na_ai_training_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("na_ai_processing_jobs.id", ondelete="CASCADE"), nullable=True, index=True)
    source_id = Column(Integer, ForeignKey("na_ai_knowledge_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(String(20), default="INFO", nullable=False)  # INFO, WARNING, ERROR
    stage = Column(String(50), nullable=False)
    message = Column(Text, nullable=False)
    details_json = Column(JSONB, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    job = relationship("ProcessingJob", back_populates="logs")


# 12. na_ai_conversations
class Conversation(Base):
    __tablename__ = "na_ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="RESTRICT"), nullable=False)
    class_id = Column(Integer, ForeignKey("na_ai_classes.id", ondelete="SET NULL"), nullable=True)
    chapter_id = Column(Integer, ForeignKey("na_ai_chapters.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), default="New Biology Lesson", nullable=False)
    mode = Column(String(30), default="learn", nullable=False)  # learn | doubt | revision
    is_archived = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")
    lessons = relationship("Lesson", back_populates="conversation", cascade="all, delete-orphan")


# 13. na_ai_messages
class Message(Base):
    __tablename__ = "na_ai_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("na_ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # 'student' | 'assistant'
    content = Column(Text, nullable=False)
    mode = Column(String(30), nullable=True)
    lesson_id = Column(Integer, ForeignKey("na_ai_lessons.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="messages")


# 14. na_ai_lessons
class Lesson(Base):
    __tablename__ = "na_ai_lessons"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("na_ai_conversations.id", ondelete="CASCADE"), nullable=True, index=True)
    subject_id = Column(Integer, ForeignKey("na_ai_subjects.id", ondelete="RESTRICT"), nullable=False)
    chapter_id = Column(Integer, ForeignKey("na_ai_chapters.id", ondelete="SET NULL"), nullable=True)
    mode = Column(String(30), nullable=False)
    lesson_title = Column(String(500), nullable=False)
    schema_version = Column(String(20), default="1.0", nullable=False)
    is_grounded = Column(Boolean, default=True, nullable=False)
    validation_status = Column(String(30), default="passed", nullable=False)  # passed | fallback | rejected
    lesson_json = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="lessons")
    blocks = relationship("LessonBlock", back_populates="lesson", cascade="all, delete-orphan")
    source_references = relationship("SourceReference", back_populates="lesson", cascade="all, delete-orphan")
    feedbacks = relationship("Feedback", back_populates="lesson", cascade="all, delete-orphan")


# 15. na_ai_lesson_blocks
class LessonBlock(Base):
    __tablename__ = "na_ai_lesson_blocks"

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("na_ai_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    block_key = Column(String(100), nullable=False)  # e.g., block_1
    block_order = Column(Integer, nullable=False)
    block_type = Column(String(50), nullable=False)
    content_json = Column(JSONB, nullable=False)
    narration_text = Column(Text, nullable=True)
    duration_estimate = Column(Float, default=5.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lesson = relationship("Lesson", back_populates="blocks")
    audio_segments = relationship("AudioSegment", back_populates="block", cascade="all, delete-orphan")


# 16. na_ai_audio_segments
class AudioSegment(Base):
    __tablename__ = "na_ai_audio_segments"

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("na_ai_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    block_id = Column(Integer, ForeignKey("na_ai_lesson_blocks.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_index = Column(Integer, default=0, nullable=False)
    storage_ref = Column(String(1000), nullable=True)
    duration_seconds = Column(Float, default=0.0, nullable=False)
    alignment_json = Column(JSONB, default=list, nullable=False)  # word/sentence timing offsets
    tts_model = Column(String(100), nullable=True)
    tts_voice = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    block = relationship("LessonBlock", back_populates="audio_segments")


# 17. na_ai_source_references
class SourceReference(Base):
    __tablename__ = "na_ai_source_references"

    id = Column(Integer, primary_key=True, index=True)
    lesson_id = Column(Integer, ForeignKey("na_ai_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = Column(Integer, ForeignKey("na_ai_knowledge_sources.id", ondelete="CASCADE"), nullable=False)
    chunk_id = Column(Integer, ForeignKey("na_ai_content_chunks.id", ondelete="SET NULL"), nullable=True)
    block_key = Column(String(100), nullable=True)
    citation_label = Column(String(500), nullable=False)  # Never exposes internal storage path
    page_number = Column(Integer, nullable=True)
    timestamp_start = Column(Float, nullable=True)
    relevance_score = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lesson = relationship("Lesson", back_populates="source_references")


# 18. na_ai_feedback
class Feedback(Base):
    __tablename__ = "na_ai_feedback"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(Integer, ForeignKey("na_ai_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)  # 1-5
    is_helpful = Column(Boolean, nullable=True)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    lesson = relationship("Lesson", back_populates="feedbacks")


# 19. na_ai_settings
class SystemSetting(Base):
    __tablename__ = "na_ai_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False, index=True)
    value_json = Column(JSONB, nullable=False)
    description = Column(String(500), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

