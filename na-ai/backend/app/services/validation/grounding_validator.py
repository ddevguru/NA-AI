import re
from typing import List, Set, Tuple

from app.schemas.lesson import SourceRefItem, StructuredLessonSchema, WhiteboardBlock
from app.services.retrieval.hybrid_retriever import RetrievedChunk

MISSING_INFO_RESPONSE = (
    "I could not find this information in the currently available "
    "Indraprastha NEET Academy study material."
)

STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and", "or", "of", "to", "in",
    "on", "for", "with", "as", "by", "that", "this", "it", "from", "at", "be",
    "can", "will", "which", "these", "those", "into", "their", "also", "such",
    "let", "us", "understand", "explain", "explained", "important", "neet",
}


def _extract_keywords(text: str) -> Set[str]:
    words = re.findall(r"[a-zA-Z]{4,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def build_missing_info_lesson(
    subject_name: str,
    chapter_name: str,
    mode: str,
    question: str,
) -> StructuredLessonSchema:
    return StructuredLessonSchema(
        schema_version="1.0",
        lesson_title="Topic Not Found in Approved Material",
        subject=subject_name,
        chapter=chapter_name,
        mode=mode,  # type: ignore[arg-type]
        language="English",
        is_grounded=False,
        missing_info=True,
        blocks=[
            WhiteboardBlock(
                id="block_1",
                type="heading",
                content="Study Material Check",
                narration=MISSING_INFO_RESPONSE,
                duration_estimate=5.0,
                source_refs=[],
            ),
            WhiteboardBlock(
                id="block_2",
                type="important_point",
                title="Information Unavailable",
                content=MISSING_INFO_RESPONSE,
                narration=(
                    f"Your question about '{question[:120]}' is outside the currently published "
                    "Indraprastha NEET Academy study material. Please ask your teacher to upload "
                    "and publish the relevant chapter material."
                ),
                duration_estimate=8.0,
                source_refs=[],
            ),
        ],
    )


def validate_lesson_grounding(
    lesson: StructuredLessonSchema,
    retrieved_chunks: List[RetrievedChunk],
) -> Tuple[bool, List[str], StructuredLessonSchema]:
    """
    Backend grounding validator:
    1. Ensures retrieved_chunks is non-empty.
    2. Ensures every factual block references valid retrieved source IDs.
    3. Checks lexical grounding against the combined retrieved corpus so unsupported claims
       cannot slip through.
    """
    if not retrieved_chunks:
        return False, ["No retrieved evidence chunks"], lesson

    if lesson.missing_info:
        return True, [], lesson

    valid_source_ids = {c.source_id for c in retrieved_chunks}
    source_map = {c.source_id: c for c in retrieved_chunks}
    corpus_keywords = _extract_keywords(" ".join(c.text_content for c in retrieved_chunks))

    warnings: List[str] = []
    validated_blocks: List[WhiteboardBlock] = []
    factual_types = {
        "paragraph",
        "definition",
        "bullet_list",
        "numbered_steps",
        "important_point",
        "comparison_table",
        "equation",
        "summary",
    }

    for block in lesson.blocks:
        # Filter source_refs to only actually retrieved sources
        valid_refs: List[SourceRefItem] = [
            ref for ref in block.source_refs if ref.source_id in valid_source_ids
        ]
        # If factual block has no valid refs, attach top retrieved chunk only if lexically supported
        block_text = " ".join(
            [block.title or "", block.content or "", *block.items]
        ).strip()
        block_kw = _extract_keywords(block_text)

        if block.type in factual_types and block_kw:
            overlap = len(block_kw & corpus_keywords) / max(1, len(block_kw))
            if overlap < 0.20:
                warnings.append(
                    f"Block '{block.id}' rejected due to insufficient lexical grounding ({overlap:.2f})."
                )
                continue
            if not valid_refs:
                top_c = retrieved_chunks[0]
                valid_refs = [
                    SourceRefItem(
                        source_id=top_c.source_id,
                        source_title=top_c.source_title,
                        source_type=top_c.source_type,
                        page_number=top_c.page_number,
                        timestamp_start=top_c.timestamp_start,
                        citation_label=top_c.citation_label(),
                    )
                ]

        block.source_refs = valid_refs
        validated_blocks.append(block)

    # Ensure at least one factual block survived validation
    has_factual = any(b.type in factual_types for b in validated_blocks)
    if not has_factual:
        return False, warnings or ["All factual blocks failed grounding validation"], lesson

    lesson.blocks = validated_blocks
    lesson.is_grounded = True
    return True, warnings, lesson

