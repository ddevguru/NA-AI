from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


SupportedBlockType = Literal[
    "heading",
    "subheading",
    "paragraph",
    "definition",
    "bullet_list",
    "numbered_steps",
    "important_point",
    "diagram",
    "diagram_label",
    "flowchart",
    "comparison_table",
    "equation",
    "summary",
    "source_reference",
]


class SourceRefItem(BaseModel):
    source_id: int
    source_title: str
    source_type: str  # pdf | youtube
    page_number: Optional[int] = None
    timestamp_start: Optional[float] = None
    citation_label: str


class DiagramAnnotation(BaseModel):
    label: str
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    description: Optional[str] = None


class WhiteboardBlock(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: SupportedBlockType
    title: Optional[str] = None
    content: Optional[str] = None
    items: List[str] = Field(default_factory=list)
    table_headers: List[str] = Field(default_factory=list)
    table_rows: List[List[str]] = Field(default_factory=list)
    diagram_id: Optional[str] = None
    diagram_image_url: Optional[str] = None
    diagram_caption: Optional[str] = None
    diagram_annotations: List[DiagramAnnotation] = Field(default_factory=list)
    flowchart_nodes: List[Dict[str, Any]] = Field(default_factory=list)
    narration: str = Field(default="", max_length=3000)
    duration_estimate: float = Field(default=5.0, ge=1.0, le=120.0)
    source_refs: List[SourceRefItem] = Field(default_factory=list)

    @field_validator("content", "narration", "title", mode="before")
    @classmethod
    def disallow_html_scripts(cls, v):
        if isinstance(v, str) and ("<script" in v.lower() or "javascript:" in v.lower()):
            raise ValueError("Executable HTML or JavaScript is not permitted in whiteboard blocks")
        return v


class StructuredLessonSchema(BaseModel):
    schema_version: str = "1.0"
    lesson_title: str
    subject: str
    chapter: str
    mode: Literal["learn", "doubt", "revision"]
    language: str = "English"
    is_grounded: bool = True
    missing_info: bool = False
    conflict_warning: Optional[str] = None
    blocks: List[WhiteboardBlock] = Field(default_factory=list)

