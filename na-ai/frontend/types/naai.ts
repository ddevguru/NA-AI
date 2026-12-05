export type UserRole = "admin" | "student";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
}

export interface Subject {
  id: number;
  name: string;
  slug: string;
  description?: string;
  is_enabled: boolean;
  ai_config: Record<string, unknown>;
  display_order: number;
}

export interface AcademicClass {
  id: number;
  subject_id: number;
  name: string;
  description?: string;
  is_enabled: boolean;
}

export interface Chapter {
  id: number;
  subject_id: number;
  class_id: number;
  chapter_number: number;
  name: string;
  description?: string;
  is_enabled: boolean;
}

export interface KnowledgeSource {
  id: number;
  title: string;
  source_type: "pdf" | "youtube";
  subject_id: number;
  class_id: number;
  chapter_id: number;
  topic_id?: number | null;
  description?: string;
  tags: string[];
  current_version_number: number;
  processing_status: string;
  is_published: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  published_at?: string | null;
}

export interface ProcessingJob {
  id: number;
  source_id: number;
  job_type: string;
  status: string;
  progress_percent: number;
  error_message?: string | null;
  stats_json: Record<string, unknown>;
  created_at: string;
  completed_at?: string | null;
}

export interface TrainingLog {
  id: number;
  job_id?: number | null;
  source_id: number;
  level: string;
  stage: string;
  message: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface SourceRefItem {
  source_id: number;
  source_title: string;
  source_type: string;
  page_number?: number | null;
  timestamp_start?: number | null;
  citation_label: string;
}

export interface DiagramAnnotation {
  label: string;
  x: number;
  y: number;
  description?: string;
}

export interface WordAlignment {
  word: string;
  start: number;
  end: number;
}

export interface WhiteboardBlock {
  id: string;
  type:
    | "heading"
    | "subheading"
    | "paragraph"
    | "definition"
    | "bullet_list"
    | "numbered_steps"
    | "important_point"
    | "diagram"
    | "diagram_label"
    | "flowchart"
    | "comparison_table"
    | "equation"
    | "summary"
    | "source_reference";
  title?: string;
  content?: string;
  items?: string[];
  table_headers?: string[];
  table_rows?: string[][];
  diagram_id?: string;
  diagram_image_url?: string | null;
  diagram_caption?: string;
  diagram_annotations?: DiagramAnnotation[];
  flowchart_nodes?: Array<{ step?: string; label: string; detail?: string }>;
  narration: string;
  duration_estimate: number;
  source_refs: SourceRefItem[];
  audio_segment_id?: number | null;
  audio_duration_seconds?: number;
  alignment?: WordAlignment[];
}

export interface StructuredLesson {
  id?: number;
  schema_version: string;
  lesson_title: string;
  subject: string;
  chapter: string;
  mode: "learn" | "doubt" | "revision";
  language: string;
  is_grounded: boolean;
  missing_info: boolean;
  conflict_warning?: string | null;
  blocks: WhiteboardBlock[];
}

export interface ConversationSummary {
  id: number;
  title: string;
  mode: "learn" | "doubt" | "revision";
  subject_id: number;
  class_id?: number | null;
  chapter_id?: number | null;
  updated_at: string;
}

export interface ConversationMessage {
  id: number;
  role: "student" | "assistant";
  content: string;
  mode?: string;
  lesson?: StructuredLesson | null;
  created_at: string;
}

