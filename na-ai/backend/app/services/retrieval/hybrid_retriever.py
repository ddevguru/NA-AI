import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_pgvector_available
from app.models.entities import ContentChunk, KnowledgeSource, Subject
from app.services.embeddings.openai_embeddings import generate_embeddings


COMMON_BIO_MISSPELLINGS = {
    "ernt": "ernst",
    "mayer": "mayr",
    "meyer": "mayr",
    "linneus": "linnaeus",
    "lineus": "linnaeus",
    "taxanomy": "taxonomy",
    "herbariam": "herbarium",
    "phylogeni": "phylogeny",
    "nomenclatur": "nomenclature",
    "mangiferra": "mangifera",
    "chloroplst": "chloroplast",
    "photosyntheis": "photosynthesis",
}


def normalize_biology_query(query: str) -> str:
    """Fix common Biology proper-noun and scientific spelling variants before retrieval."""
    tokens = re.split(r"(\W+)", query)
    fixed = [COMMON_BIO_MISSPELLINGS.get(t.lower(), t) for t in tokens]
    return "".join(fixed)


@dataclass
class RetrievedChunk:
    chunk_id: int
    source_id: int
    source_title: str
    source_type: str
    text_content: str
    content_type: str
    page_number: Optional[int]
    timestamp_start: Optional[float]
    timestamp_end: Optional[float]
    vector_score: float
    fts_score: float
    combined_score: float
    metadata_json: Dict[str, Any]

    def citation_label(self) -> str:
        clean_title = re.sub(r"\ballen\b", "Academy", self.source_title, flags=re.IGNORECASE)
        if self.source_type == "pdf" and self.page_number is not None:
            return f"{clean_title} (Page {self.page_number})"
        if self.source_type == "youtube" and self.timestamp_start is not None:
            mins = int(self.timestamp_start // 60)
            secs = int(self.timestamp_start % 60)
            return f"{clean_title} ({mins:02d}:{secs:02d})"
        return clean_title


def _cosine_similarity(a: List[float], b: List[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def hybrid_retrieve(
    db: Session,
    query: str,
    subject_id: int,
    class_id: Optional[int] = None,
    chapter_id: Optional[int] = None,
    top_k: Optional[int] = None,
    include_unpublished: bool = False,
) -> List[RetrievedChunk]:
    """
    Hybrid retrieval combining:
    1. Metadata filtering (subject enabled check, published check, active chunks only)
    2. Vector similarity search (pgvector cosine distance or NumPy fallback)
    3. PostgreSQL Full-Text Search (tsvector + ts_rank)
    4. Weighted score merging
    """
    settings = get_settings()
    limit_k = top_k or settings.RAG_TOP_K

    # Enforce subject isolation & enabled check unless admin testing explicitly overrides
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if not subj or (not subj.is_enabled and not include_unpublished):
        return []

    query = normalize_biology_query(query)
    query_embedding = generate_embeddings([query])[0]

    # Base SQLAlchemy filter
    base_q = (
        db.query(ContentChunk, KnowledgeSource)
        .join(KnowledgeSource, ContentChunk.source_id == KnowledgeSource.id)
        .filter(
            ContentChunk.subject_id == subject_id,
            ContentChunk.is_active.is_(True),
            KnowledgeSource.is_deleted.is_(False),
        )
    )
    if not include_unpublished:
        base_q = base_q.filter(KnowledgeSource.is_published.is_(True))
    if class_id is not None:
        base_q = base_q.filter(ContentChunk.class_id == class_id)
    if chapter_id is not None:
        base_q = base_q.filter(ContentChunk.chapter_id == chapter_id)

    # Full-text search scores via PostgreSQL ts_rank (OR-based meaningful Biology keywords)
    generic_q_words = {
        "what", "who", "when", "where", "which", "how", "why", "explain", "define",
        "tell", "about", "the", "and", "for", "with", "from", "are", "was", "were",
        "difference", "between", "compare", "comparison", "types", "examples",
        "importance", "notes", "chapter", "topic", "biology", "neet", "question",
        "answer", "give", "write", "short", "detail", "details", "describe",
        "kya", "hai", "batao", "dikhao", "samjhao", "iska", "uska", "diagram",
        "figure", "similar", "practice", "pyq", "mcq",
    }
    kw_tokens = [
        w.lower()
        for w in re.findall(r"[a-zA-Z]{3,}", query)
        if w.lower() not in generic_q_words
    ]
    if kw_tokens:
        or_ts_expr = " | ".join(dict.fromkeys(kw_tokens))
        ts_query = func.to_tsquery("english", or_ts_expr)
    else:
        ts_query = func.plainto_tsquery("english", query)

    fts_rows = (
        base_q.with_entities(
            ContentChunk.id,
            func.ts_rank(ContentChunk.search_tsv, ts_query).label("rank"),
        )
        .filter(ContentChunk.search_tsv.op("@@")(ts_query))
        .all()
    )
    fts_scores: Dict[int, float] = {cid: float(rank or 0.0) for cid, rank in fts_rows}
    max_fts = max(fts_scores.values()) if fts_scores else 1.0
    if max_fts <= 0.0:
        max_fts = 1.0

    is_lightweight = settings.EMBEDDING_BACKEND.lower() == "lightweight"
    vec_weight = 0.35 if is_lightweight else 0.70
    fts_weight = 0.65 if is_lightweight else 0.30

    # Vector similarity (use pgvector when populated, otherwise fall back cleanly to embedding_json)
    pgvector_ok = check_pgvector_available()
    candidates: List[RetrievedChunk] = []

    if pgvector_ok:
        emb_str = "[" + ",".join(f"{x:.8f}" for x in query_embedding) + "]"
        sql_filters = [
            "c.subject_id = :subject_id",
            "c.is_active = TRUE",
            "s.is_deleted = FALSE",
        ]
        params: Dict[str, Any] = {
            "subject_id": subject_id,
            "vec": emb_str,
            "lim": max(limit_k * 3, 24),
        }
        if not include_unpublished:
            sql_filters.append("s.is_published = TRUE")
        if class_id is not None:
            sql_filters.append("c.class_id = :class_id")
            params["class_id"] = class_id
        if chapter_id is not None:
            sql_filters.append("c.chapter_id = :chapter_id")
            params["chapter_id"] = chapter_id

        where_clause = " AND ".join(sql_filters)
        sql = text(
            f"""
            SELECT c.id, c.source_id, s.title, s.source_type, c.text_content,
                   c.content_type, c.page_number, c.timestamp_start, c.timestamp_end,
                   c.metadata_json,
                   1.0 - (c.embedding <=> CAST(:vec AS vector)) AS vec_sim
            FROM na_ai_content_chunks c
            JOIN na_ai_knowledge_sources s ON c.source_id = s.id
            WHERE {where_clause} AND c.embedding IS NOT NULL
            ORDER BY c.embedding <=> CAST(:vec AS vector)
            LIMIT :lim
            """
        )
        try:
            rows = db.execute(sql, params).fetchall()
        except Exception:
            rows = []
        for r in rows:
            cid = r[0]
            vec_sim = max(0.0, float(r[10] or 0.0))
            fts_norm = fts_scores.get(cid, 0.0) / max_fts
            combined = vec_weight * vec_sim + fts_weight * fts_norm
            candidates.append(
                RetrievedChunk(
                    chunk_id=cid,
                    source_id=r[1],
                    source_title=r[2],
                    source_type=r[3],
                    text_content=r[4],
                    content_type=r[5],
                    page_number=r[6],
                    timestamp_start=r[7],
                    timestamp_end=r[8],
                    vector_score=round(vec_sim, 4),
                    fts_score=round(fts_norm, 4),
                    combined_score=round(combined, 4),
                    metadata_json=r[9] or {},
                )
            )

    if not candidates:
        # Fallback to portable JSONB embedding similarity (also handles seeded chunks where c.embedding is NULL)
        rows = base_q.all()
        for chunk, source in rows:
            emb = chunk.embedding_json
            if not emb:
                continue
            vec_sim = max(0.0, _cosine_similarity(query_embedding, emb))
            fts_norm = fts_scores.get(chunk.id, 0.0) / max_fts
            combined = vec_weight * vec_sim + fts_weight * fts_norm
            candidates.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    source_id=source.id,
                    source_title=source.title,
                    source_type=source.source_type,
                    text_content=chunk.text_content,
                    content_type=chunk.content_type,
                    page_number=chunk.page_number,
                    timestamp_start=chunk.timestamp_start,
                    timestamp_end=chunk.timestamp_end,
                    vector_score=round(vec_sim, 4),
                    fts_score=round(fts_norm, 4),
                    combined_score=round(combined, 4),
                    metadata_json=chunk.metadata_json or {},
                )
            )

    candidates.sort(key=lambda x: x.combined_score, reverse=True)
    return candidates[:limit_k]

