import json
import re
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Chapter, Message, Subject
from app.schemas.lesson import SourceRefItem, StructuredLessonSchema, WhiteboardBlock
from app.services.retrieval.hybrid_retriever import RetrievedChunk, hybrid_retrieve
from app.services.validation.grounding_validator import (
    MISSING_INFO_RESPONSE,
    build_missing_info_lesson,
    validate_lesson_grounding,
)

VALIDATED_SVG_DIAGRAMS = [
    ("taxonomic_hierarchy", ["taxonomy", "taxonomic", "hierarchy", "kingdom", "phylum", "genus", "species", "category", "categories"]),
    ("binomial_nomenclature", ["binomial", "nomenclature", "linnaeus", "scientific name", "mangifera", "indica", "epithet"]),
    ("living_characteristics_flowchart", ["living", "growth", "reproduction", "metabolism", "consciousness", "defining"]),
    ("chloroplast_structure", ["chloroplast", "thylakoid", "granum", "grana", "stroma"]),
    ("photosynthesis_light_dark_reaction", ["photosynthesis", "light reaction", "calvin", "atp", "nadph", "rubisco"]),
]


def contextualize_query(question: str, recent_messages: List[Message]) -> str:
    """Resolve follow-up pronouns and diagram/practice requests using recent conversation turns."""
    if not recent_messages:
        return question
    q_lower = question.lower().strip()
    follow_up_cues = (
        "it", "its", "this", "that", "they", "their", "more", "detail",
        "diagram", "figure", "similar", "question", "questions", "mcq", "pyq",
        "example", "examples", "iska", "uska", "batao", "dikhao",
    )
    if len(q_lower.split()) <= 8 or any(re.search(rf"\b{p}\b", q_lower) for p in follow_up_cues):
        last_student = [m.content for m in recent_messages if m.role == "student"]
        if last_student:
            return f"{last_student[-1]} {question}"
    return question


def _find_relevant_pdf_diagram(
    db: Session,
    theory_chunks: List[RetrievedChunk],
) -> Optional[Dict[str, Any]]:
    """Find a valid, non-black-mask embedded diagram from trained PDFs."""
    from PIL import Image, ImageStat
    from app.models.entities import KnowledgeSource

    source_ids = list({c.source_id for c in theory_chunks if c.source_type == "pdf"})
    if not source_ids:
        return None
    sources = {
        s.id: s
        for s in db.query(KnowledgeSource).filter(KnowledgeSource.id.in_(source_ids)).all()
    }
    for c in theory_chunks:
        src = sources.get(c.source_id)
        if not src or c.page_number is None:
            continue
        diagrams = (src.metadata_json or {}).get("extracted_diagrams", [])
        for page_delta in (0, 1, -1):
            target_page = c.page_number + page_delta
            for d in diagrams:
                if d.get("page_number") != target_page:
                    continue
                w, h = d.get("width", 0), d.get("height", 0)
                if not (220 <= w <= 1600 and 200 <= h <= 1400):
                    continue
                aspect = w / max(1, h)
                if not (0.5 <= aspect <= 2.4):
                    continue
                ref_path = d.get("storage_ref")
                if not ref_path:
                    continue
                # Reject solid-black or blank PDF SMask images
                try:
                    with Image.open(ref_path) as im:
                        stat = ImageStat.Stat(im.convert("L"))
                        if stat.stddev[0] < 18.0 or stat.mean[0] < 15.0:
                            continue
                except Exception:
                    continue
                return {
                    "diagram_url": f"/student/diagram/{src.id}/{d['diagram_id']}",
                    "page_number": target_page,
                    "source": c,
                }
    return None


def _pick_diagram_id(text: str) -> Optional[str]:
    lower = text.lower()
    best_id = None
    best_hits = 0
    for diag_id, keywords in VALIDATED_SVG_DIAGRAMS:
        hits = sum(1 for kw in keywords if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_id = diag_id
    return best_id if best_hits >= 1 else None


def _split_clean_sentences(text: str) -> List[str]:
    # Strip Allen/NCERT headers, footers, private-use box glyphs, and table pipes
    cleaned = re.sub(r"www\.allen\.in|NEET\s*:\s*Biology|The Living World\s*\[\s*\d+\s*\]", " ", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[\s*\d+\s*\]", " ", cleaned)
    cleaned = re.sub(r"[\uf000-\uf8ff▯■●▪|→]+", " ", cleaned)
    cleaned = re.sub(r"NCERT\s*Question\s*:.*?(?=\.|$)", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?<!\n)\n(?!\n)", " ", cleaned)
    cleaned = re.sub(r"•", ". ", cleaned)
    cleaned = re.sub(r"(\b\d+\.\d+\s+[A-Z][A-Z\s]{4,35})(?=\s+[A-Z][a-z])", r"\1: ", cleaned)
    raw = re.split(r"(?<=[.!?])\s+|\n{2,}", cleaned)
    out = []
    for s in raw:
        s = re.sub(r"\b(i{1,3}|iv|v|vi)\.\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s+", " ", s).strip(" .-\t:-")
        # Skip mashed-up table dumps (e.g. "Categories Mango Kingdom Plantae Division ...")
        if s.lower().startswith(("categories ", "classification of ")) and s.count(" ") > 12:
            continue
        if len(s) >= 35 and s[0].isalnum():
            if s[-1] not in ".!?":
                s += "."
            out.append(s)
    return out


def _is_mcq_noise(sentence: str) -> bool:
    """Detect raw MCQ option fragments, match-the-column option keys, or incomplete test prompts."""
    lower = sentence.lower()
    if any(p in lower for p in (
        "which of the following", "mark the correct", "all of them",
        "none of these", "options represents", "match the following",
        "select the correct", "a - ", "b - ", "c - ",
    )):
        return True
    if re.search(r"\(\d\)|^\d+\)|\b[1-4]\)|\[neet|___+", lower):
        return True
    if sentence.count("?") > 0 and len(sentence.split()) < 18:
        return True
    return False


def _is_practice_source(chunk: RetrievedChunk) -> bool:
    t = chunk.source_title.lower()
    return any(k in t for k in ("practice", "pyq", "sheet", "test"))


def _check_ambiguous_topic(
    question: str,
    subject_name: str,
    chapter_name: str,
    mode: str,
    retrieved: List[RetrievedChunk],
) -> Optional[StructuredLessonSchema]:
    """
    If a student asks an ambiguous multi-context Biology term (e.g. 'Explain Prophase'
    without specifying Mitosis or Meiosis) and multiple contexts exist in the retrieved
    academy material, ask a concise teacher clarification before diving into both.
    """
    q_low = question.lower()
    if any(w in q_low for w in ("mitosis", "meiosis", "both", "compare", "difference")):
        return None

    multi_context_terms = ("prophase", "metaphase", "anaphase", "telophase")
    matched = next((t for t in multi_context_terms if re.search(rf"\b{t}\b", q_low)), None)
    if not matched:
        return None

    corpus = " ".join(c.text_content.lower() for c in retrieved)
    if "mitosis" in corpus and "meiosis" in corpus:
        term_title = matched.title()
        prompt_msg = (
            f"{term_title} occurs in both Mitosis and Meiosis (Prophase I / II). "
            f"Would you like the explanation of {term_title} in Mitosis, Meiosis, or Both?"
        )
        return StructuredLessonSchema(
            schema_version="1.0",
            lesson_title=f"Clarify Scope: {term_title}",
            subject=subject_name,
            chapter=chapter_name,
            mode=mode,  # type: ignore[arg-type]
            language="English",
            is_grounded=True,
            missing_info=False,
            blocks=[
                WhiteboardBlock(
                    id="block_1",
                    type="heading",
                    content=f"{term_title}: Mitosis or Meiosis?",
                    narration=prompt_msg,
                    duration_estimate=6.0,
                    source_refs=[],
                ),
                WhiteboardBlock(
                    id="block_2",
                    type="important_point",
                    title="Choose Which One to Study",
                    content=prompt_msg,
                    narration="",
                    duration_estimate=3.0,
                    source_refs=[],
                ),
            ],
        )
    return None


def _build_local_pedagogical_lesson(
    db: Session,
    question: str,
    subject_name: str,
    chapter_name: str,
    mode: str,
    retrieved: List[RetrievedChunk],
) -> StructuredLessonSchema:
    """
    100% self-hosted grounded Biology lesson synthesizer.
    Builds structured whiteboard blocks strictly from retrieved PDF & YouTube chunks.
    """
    q_normalized = re.sub(r"\bmayer\b", "mayr", question, flags=re.IGNORECASE)
    q_terms = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", q_normalized)}
    q_phrases = [
        p.strip()
        for p in re.findall(r"\b[a-zA-Z]{4,}\s+[a-zA-Z]{4,}\b", q_normalized.lower())
        if not p.startswith(("what ", "who ", "explain ", "define ", "which "))
    ]

    def make_ref(c: RetrievedChunk) -> SourceRefItem:
        clean_title = re.sub(r"\ballen\b", "Academy", c.source_title, flags=re.IGNORECASE)
        return SourceRefItem(
            source_id=c.source_id,
            source_title=clean_title,
            source_type=c.source_type,
            page_number=c.page_number,
            timestamp_start=c.timestamp_start,
            citation_label=c.citation_label(),
        )

    # Separate clean Theory chunks (NCERT / Academy / YouTube) from Practice Question chunks
    pure_theory_chunks = [c for c in retrieved if not _is_practice_source(c)]
    theory_chunks = pure_theory_chunks or retrieved
    practice_chunks = [c for c in retrieved if _is_practice_source(c)]

    # Rank clean explanatory sentences from Theory chunks
    ranked_sentences: List[tuple[float, str, RetrievedChunk]] = []
    seen_sent = set()
    for c in theory_chunks:
        for sent in _split_clean_sentences(c.text_content):
            if _is_mcq_noise(sent):
                continue
            norm = sent.lower()
            if norm in seen_sent:
                continue
            seen_sent.add(norm)
            s_terms = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", sent)}
            overlap = len(q_terms & s_terms)
            phrase_bonus = sum(0.55 for p in q_phrases if p in norm)
            score = (c.combined_score * 0.6) + (0.45 * overlap) + phrase_bonus
            ranked_sentences.append((score, sent, c))

    ranked_sentences.sort(key=lambda x: x[0], reverse=True)
    # Strict Topic Scoping: keep only sentences that actually overlap with the asked topic
    # so NA does not spill over into neighboring topics (e.g., Metaphase when Prophase was asked).
    topic_focused = [
        (sc, s, c) for sc, s, c in ranked_sentences
        if (q_terms & {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", s)})
    ]
    if len(topic_focused) >= 2:
        ranked_sentences = topic_focused
    top_chunks = theory_chunks[:3]

    blocks: List[WhiteboardBlock] = []
    stem_for_title = re.split(r"\([a-d1-4]\)", question, maxsplit=1, flags=re.IGNORECASE)[0].strip()
    lesson_title = stem_for_title.rstrip("?").title()[:90] or f"{chapter_name} Lesson"

    # Block 1: Heading
    blocks.append(
        WhiteboardBlock(
            id="block_1",
            type="heading",
            content=lesson_title,
            narration=f"Welcome to Indraprastha NEET Academy. Today in {mode} mode, let us study {lesson_title} from {chapter_name}.",
            duration_estimate=5.0,
            source_refs=[make_ref(top_chunks[0])],
        )
    )

    q_low = q_normalized.lower()
    stem_low = re.split(r"\([a-d1-4]\)", q_low, maxsplit=1)[0].strip()
    is_scientist_q = any(k in stem_low for k in ("mayr", "linnaeus", "john ray", "darwin", "who is", "scientist"))
    wants_diagram = any(k in stem_low for k in ("diagram", "figure", "fig", "chart", "flowchart", "structure", "hierarchy", "binomial"))
    wants_practice = mode == "revision" or any(k in stem_low for k in ("similar question", "practice question", "mcq", "pyq", "quiz"))
    wants_mango_table = (
        any(k in stem_low for k in ("mango", "mangifera", "table 1.1", "classification table"))
        or ("human" in stem_low and any(k in stem_low for k in ("taxonomic", "classification", "compare", "category", "categories")))
    )

    # Detect if student pasted an MCQ with options (a)/(b)/(c)/(d) or (1)/(2)/(3)/(4)
    mcq_opts = re.findall(r"\(([a-d1-4])\)\s*([^\n(]+)", question, flags=re.IGNORECASE)
    is_mcq_question = len(mcq_opts) >= 2
    mcq_answer_prefix = ""
    if is_mcq_question:
        evidence_blob = " ".join(c.text_content.lower() for c in retrieved)
        matched_opts = []
        all_of_these_label = None
        for opt_lbl, opt_txt in mcq_opts:
            opt_clean = opt_txt.strip()
            if any(k in opt_clean.lower() for k in ("all of these", "all of the above", "both")):
                all_of_these_label = f"({opt_lbl}) {opt_clean}"
                continue
            opt_words = [w.lower() for w in re.findall(r"[a-zA-Z]{4,}", opt_clean)]
            if opt_words and any(w in evidence_blob for w in opt_words):
                matched_opts.append(f"({opt_lbl}) {opt_clean}")
        if all_of_these_label and len(matched_opts) >= 2:
            mcq_answer_prefix = f"Correct Answer: {all_of_these_label} — {', '.join(matched_opts)} are all non-reproducing examples in the academy material. "
        elif len(matched_opts) == 1:
            mcq_answer_prefix = f"Correct Answer: {matched_opts[0]}. "

    # Block 2: Core Concept (concise: 1 sentence for MCQs, 2 for concepts, 4 for scientist bio)
    intro_count = 4 if is_scientist_q else (1 if is_mcq_question else 2)
    intro_sents = [s for _, s, _ in ranked_sentences[:intro_count]]
    # Strip any trailing MCQ option numbers like '2) ...' if a practice sentence slipped in
    clean_intro_sents = [re.split(r"\s+[1-4]\)\s+", s)[0].strip() for s in intro_sents]
    if clean_intro_sents:
        intro_body = " ".join(clean_intro_sents)
    else:
        raw_fallback = re.sub(r"www\.allen\.in|\[\s*\d+\s*\]|\ballen\b|NEET\s*:\s*Biology", " ", top_chunks[0].text_content, flags=re.IGNORECASE)
        raw_fallback = re.sub(r"\(\d+\)[^.(]*", " ", raw_fallback)
        raw_fallback = re.sub(r"\s+", " ", raw_fallback).strip()
        intro_body = raw_fallback[:260]
    intro_text = f"{mcq_answer_prefix}{intro_body}".strip()
    blocks.append(
        WhiteboardBlock(
            id="block_2",
            type="definition" if mode in ("learn", "revision") else "paragraph",
            title="Answer & Explanation" if is_mcq_question else ("Scientist Profile & Contribution" if is_scientist_q else "Core Concept"),
            content=intro_text,
            narration=intro_text,
            duration_estimate=max(5.0, round(len(intro_text.split()) / 2.4, 1)),
            source_refs=[make_ref(c) for c in top_chunks[:2]],
        )
    )

    # Block 3: Visual Biology Diagram (only when relevant to the question or explicitly requested, never on scientist bios)
    diag_id = _pick_diagram_id(q_low) if wants_diagram and not is_scientist_q else None
    pdf_diag = _find_relevant_pdf_diagram(db, top_chunks) if wants_diagram and not is_scientist_q else None
    if diag_id or pdf_diag:
        diag_ref_source = pdf_diag["source"] if pdf_diag else top_chunks[0]
        blocks.append(
            WhiteboardBlock(
                id=f"block_{len(blocks) + 1}",
                type="diagram",
                title="Visual Biology Diagram (Figure)",
                diagram_id=diag_id or "taxonomic_hierarchy",
                diagram_image_url=pdf_diag["diagram_url"] if pdf_diag else None,
                diagram_caption=f"Labelled Biology diagram for {lesson_title}",
                narration=f"Observe the labelled Biology diagram on your board for {lesson_title}.",
                duration_estimate=5.0,
                source_refs=[make_ref(diag_ref_source)],
            )
        )

    # Block 4: Comparison Table ONLY when explicitly asked about Mango vs Human / Table 1.1
    if wants_mango_table:
        table_narration = "Here is the comparison table of taxonomic categories for Mango and Human."
        blocks.append(
            WhiteboardBlock(
                id=f"block_{len(blocks) + 1}",
                type="comparison_table",
                title="Taxonomic Categories: Mango vs Human (Table 1.1)",
                table_headers=["Category", "Mango (Plant)", "Human (Animal)"],
                table_rows=[
                    ["Kingdom", "Plantae", "Animalia"],
                    ["Phylum / Division", "Angiospermae", "Chordata"],
                    ["Class", "Dicotyledonae", "Mammalia"],
                    ["Order", "Sapindales", "Primata"],
                    ["Family", "Anacardiaceae", "Hominidae"],
                    ["Genus", "Mangifera", "Homo"],
                    ["Species", "Mangifera indica", "Homo sapiens"],
                ],
                narration=table_narration,
                duration_estimate=5.0,
                source_refs=[make_ref(top_chunks[0])],
            )
        )

    # Block 5: Concise Key Points (2-3 crisp bullets; skipped for scientist bios & direct MCQs)
    max_bullets = 2 if mode == "doubt" else 3
    key_points = [] if (is_scientist_q or is_mcq_question) else [s for _, s, _ in ranked_sentences[intro_count : intro_count + max_bullets]]
    if key_points:
        all_points_narration = " ".join(
            p if p.endswith((".", "!", "?")) else f"{p}." for p in key_points
        )
        blocks.append(
            WhiteboardBlock(
                id=f"block_{len(blocks) + 1}",
                type="bullet_list",
                title="Key Explanation & Scientific Facts" if mode != "revision" else "High-Yield NEET Points",
                items=key_points,
                narration=all_points_narration,
                duration_estimate=max(6.0, round(len(all_points_narration.split()) / 2.3, 1)),
                source_refs=[make_ref(c) for c in top_chunks],
            )
        )

    # Block 6: Similar NEET Questions & Explanations ONLY when requested or in Revision mode
    mcq_items: List[str] = []
    used_explanations = set()
    if wants_practice and practice_chunks:
        for idx_p, c in enumerate(practice_chunks[:2]):
            for sent in _split_clean_sentences(c.text_content):
                if re.search(r"[A-E]\s*-\s*[P-T]", sent) or len(sent.split()) < 8:
                    continue
                s_kw = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", sent)}
                best_exp = next(
                    (
                        rs for _, rs, _ in ranked_sentences
                        if rs not in used_explanations and (s_kw & {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", rs)})
                    ),
                    ranked_sentences[min(idx_p + 1, len(ranked_sentences) - 1)][1] if ranked_sentences else None,
                )
                if best_exp and len(mcq_items) < 2:
                    used_explanations.add(best_exp)
                    mcq_items.append(f"Practice Q: {sent} Concept Explanation: {best_exp}")
                    break
    if mcq_items:
        mcq_narration = " ".join(mcq_items)
        blocks.append(
            WhiteboardBlock(
                id=f"block_{len(blocks) + 1}",
                type="numbered_steps",
                title="Similar NEET Questions & Explanations",
                items=mcq_items,
                narration=mcq_narration,
                duration_estimate=max(5.0, round(len(mcq_narration.split()) / 2.4, 1)),
                source_refs=[make_ref(c) for c in practice_chunks[:2]],
            )
        )

    # Block 6: Quick Summary (1 crisp takeaway sentence; omitted on scientist bios & direct MCQs)
    if not is_scientist_q and not is_mcq_question:
        summary_sents = [s for _, s, _ in ranked_sentences[intro_count + max_bullets : intro_count + max_bullets + 1]] or intro_sents[:1]
        summary_text = " ".join(summary_sents)
        blocks.append(
            WhiteboardBlock(
                id=f"block_{len(blocks) + 1}",
                type="summary",
                title="Quick Summary",
                content=summary_text,
                narration=summary_text,
                duration_estimate=max(4.0, round(len(summary_text.split()) / 2.4, 1)),
                source_refs=[make_ref(c) for c in top_chunks[:2]],
            )
        )

    return StructuredLessonSchema(
        schema_version="1.0",
        lesson_title=lesson_title,
        subject=subject_name,
        chapter=chapter_name,
        mode=mode,  # type: ignore[arg-type]
        language="English",
        is_grounded=True,
        missing_info=False,
        blocks=blocks,
    )


def _try_ollama_generation(
    question: str,
    subject_name: str,
    chapter_name: str,
    mode: str,
    retrieved: List[RetrievedChunk],
) -> Optional[StructuredLessonSchema]:
    settings = get_settings()
    if settings.AI_PROVIDER.lower() != "ollama":
        return None

    evidence_text = "\n\n".join(
        f"[SOURCE id={c.source_id} title=\"{c.source_title}\" citation=\"{c.citation_label()}\"]\n{c.text_content}"
        for c in retrieved[:5]
    )
    prompt = (
        f"You are NA AI, Biology teacher at Indraprastha NEET Academy.\n"
        f"Mode: {mode}. Subject: {subject_name}. Chapter: {chapter_name}.\n"
        f"Use ONLY the provided sources. Return valid JSON matching StructuredLessonSchema.\n"
        f"Question: {question}\n\nEvidence:\n{evidence_text}"
    )
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": settings.OLLAMA_MODEL,
                    "format": "json",
                    "stream": False,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            if resp.status_code == 200:
                content = resp.json().get("message", {}).get("content", "")
                return StructuredLessonSchema.model_validate_json(content)
    except Exception:
        return None
    return None


def generate_grounded_lesson(
    db: Session,
    question: str,
    subject_id: int,
    class_id: Optional[int] = None,
    chapter_id: Optional[int] = None,
    mode: str = "learn",
    recent_messages: Optional[List[Message]] = None,
    include_unpublished: bool = False,
) -> Dict[str, Any]:
    settings = get_settings()
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    subject_name = subj.name if subj else "Biology"

    chapter_name = "General"
    if chapter_id:
        ch = db.query(Chapter).filter(Chapter.id == chapter_id).first()
        if ch:
            chapter_name = ch.name

    search_query = contextualize_query(question, recent_messages or [])

    retrieved = hybrid_retrieve(
        db=db,
        query=search_query,
        subject_id=subject_id,
        class_id=class_id,
        chapter_id=chapter_id,
        top_k=settings.RAG_TOP_K,
        include_unpublished=include_unpublished,
    )

    min_sim = 0.12 if settings.EMBEDDING_BACKEND.lower() == "lightweight" else settings.RAG_MIN_SIMILARITY
    if not retrieved or retrieved[0].combined_score < min_sim:
        fallback = build_missing_info_lesson(subject_name, chapter_name, mode, question)
        return {
            "lesson": fallback,
            "retrieved_chunks": retrieved,
            "validation_warnings": ["No chunks met minimum relevance threshold."],
        }

    # Strict Topic-Keyword Guard: use stem before MCQ options so options don't dilute core_terms
    stem_only = re.split(r"\([a-d1-4]\)", search_query, maxsplit=1, flags=re.IGNORECASE)[0]
    generic_words = {
        "what", "who", "when", "where", "which", "how", "why", "explain", "define",
        "tell", "about", "difference", "between", "compare", "comparison", "types",
        "examples", "rules", "features", "importance", "notes", "chapter", "topic",
        "biology", "neet", "question", "answer", "give", "write", "short", "detail",
        "details", "describe", "study", "material", "also", "called", "given",
        "following", "organisms", "organism", "correct", "incorrect", "statement",
        "statements", "select", "choose", "option", "options", "these", "above",
        "like", "not", "does", "do",
        "kya", "hai", "batao", "dikhao", "samjhao", "iska", "uska", "diagram",
        "figure", "similar", "practice", "pyq", "mcq", "question", "questions",
    }
    norm_q = re.sub(r"\bmayer\b", "mayr", stem_only.lower(), flags=re.IGNORECASE)
    core_terms = [
        w for w in re.findall(r"[a-zA-Z]{3,}", norm_q)
        if w not in generic_words
    ]
    is_mcq_input = bool(re.search(r"\([a-d1-4]\)", search_query, flags=re.IGNORECASE))
    if core_terms:
        all_retrieved_text = " ".join(c.text_content.lower() for c in retrieved)
        matched_terms = [t for t in core_terms if t in all_retrieved_text]
        candidates_to_check = retrieved if is_mcq_input else [c for c in retrieved if not _is_practice_source(c)]
        min_hits = max(1, (len(core_terms) + 1) // 2)
        has_explanatory_hit = any(
            sum(1 for t in core_terms if re.search(rf"\b{re.escape(t)}\b", sent.lower())) >= min_hits
            and (is_mcq_input or not _is_mcq_noise(sent))
            for c in candidates_to_check
            for sent in _split_clean_sentences(c.text_content)
        ) or any(
            sum(1 for t in core_terms if re.search(rf"\b{re.escape(t)}\b", c.text_content.lower())) >= len(core_terms)
            for c in candidates_to_check
        )
        if not matched_terms or not has_explanatory_hit:
            fallback = build_missing_info_lesson(subject_name, chapter_name, mode, question)
            return {
                "lesson": fallback,
                "retrieved_chunks": retrieved,
                "validation_warnings": ["Core topic terms were not found in explanatory academy material."],
            }

    # Disambiguate multi-context topics (e.g., Prophase in Mitosis vs Meiosis) before teaching
    clarification = _check_ambiguous_topic(
        question=search_query,
        subject_name=subject_name,
        chapter_name=chapter_name,
        mode=mode,
        retrieved=retrieved,
    )
    if clarification is not None:
        return {
            "lesson": clarification,
            "retrieved_chunks": retrieved,
            "validation_warnings": [],
        }

    # Try local Ollama LLM if configured, otherwise use built-in Local Pedagogical AI Engine
    parsed = _try_ollama_generation(question, subject_name, chapter_name, mode, retrieved)
    if parsed is None:
        parsed = _build_local_pedagogical_lesson(
            db=db,
            question=question,
            subject_name=subject_name,
            chapter_name=chapter_name,
            mode=mode,
            retrieved=retrieved,
        )

    is_valid, warnings, validated_lesson = validate_lesson_grounding(parsed, retrieved)
    if not is_valid:
        fallback = build_missing_info_lesson(subject_name, chapter_name, mode, question)
        return {
            "lesson": fallback,
            "retrieved_chunks": retrieved,
            "validation_warnings": warnings,
        }

    return {
        "lesson": validated_lesson,
        "retrieved_chunks": retrieved,
        "validation_warnings": warnings,
    }
