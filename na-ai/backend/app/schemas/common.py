from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool

    class Config:
        from_attributes = True


class SubjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100)
    description: Optional[str] = None
    is_enabled: bool = False
    ai_config: Dict[str, Any] = Field(default_factory=dict)


class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_enabled: Optional[bool] = None
    ai_config: Optional[Dict[str, Any]] = None


class SubjectOut(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str]
    is_enabled: bool
    ai_config: Dict[str, Any]
    display_order: int

    class Config:
        from_attributes = True


class ClassCreate(BaseModel):
    subject_id: int
    name: str = Field(min_length=2, max_length=100)
    description: Optional[str] = None
    is_enabled: bool = True


class ClassOut(BaseModel):
    id: int
    subject_id: int
    name: str
    description: Optional[str]
    is_enabled: bool

    class Config:
        from_attributes = True


class ChapterCreate(BaseModel):
    subject_id: int
    class_id: int
    chapter_number: int = Field(ge=1, default=1)
    name: str = Field(min_length=2, max_length=255)
    description: Optional[str] = None
    is_enabled: bool = True


class ChapterOut(BaseModel):
    id: int
    subject_id: int
    class_id: int
    chapter_number: int
    name: str
    description: Optional[str]
    is_enabled: bool

    class Config:
        from_attributes = True


class KnowledgeSourceOut(BaseModel):
    id: int
    title: str
    source_type: str
    subject_id: int
    class_id: int
    chapter_id: int
    topic_id: Optional[int]
    description: Optional[str]
    tags: List[str]
    current_version_number: int
    processing_status: str
    is_published: bool
    metadata_json: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]

    class Config:
        from_attributes = True


class YouTubeUploadRequest(BaseModel):
    subject_id: int
    class_id: int
    chapter_id: int
    topic_id: Optional[int] = None
    youtube_url: str = Field(min_length=10, max_length=500)
    title: Optional[str] = None
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class ProcessingJobOut(BaseModel):
    id: int
    source_id: int
    job_type: str
    status: str
    progress_percent: int
    error_message: Optional[str]
    stats_json: Dict[str, Any]
    created_at: datetime
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class TrainingLogOut(BaseModel):
    id: int
    job_id: Optional[int]
    source_id: int
    level: str
    stage: str
    message: str
    details_json: Dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True


class AdminAITestRequest(BaseModel):
    subject_id: int
    class_id: Optional[int] = None
    chapter_id: Optional[int] = None
    question: str = Field(min_length=2, max_length=2000)
    mode: str = Field(default="doubt", pattern="^(learn|doubt|revision)$")
    include_unpublished: bool = True


class StudentChatRequest(BaseModel):
    conversation_id: Optional[int] = None
    subject_id: int
    class_id: Optional[int] = None
    chapter_id: Optional[int] = None
    mode: str = Field(default="learn", pattern="^(learn|doubt|revision)$")
    question: str = Field(min_length=1, max_length=2000)


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class FeedbackRequest(BaseModel):
    lesson_id: int
    rating: int = Field(ge=1, le=5)
    is_helpful: Optional[bool] = None
    comment: Optional[str] = Field(default=None, max_length=2000)

