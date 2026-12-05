import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.pdf.pdf_extractor import chunk_page_text, parse_page_range
from app.services.validation.grounding_validator import (
    MISSING_INFO_RESPONSE,
    build_missing_info_lesson,
    validate_lesson_grounding,
)
from app.services.retrieval.hybrid_retriever import RetrievedChunk
from app.services.youtube.youtube_extractor import (
    YouTubeValidationError,
    validate_and_extract_video_id,
)
from app.schemas.lesson import SourceRefItem, StructuredLessonSchema, WhiteboardBlock


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_seeded_subjects(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    admin_token = _login(client, "admin@indraprasthaneet.ac.in", "Admin@NA2026!")
    subjs = client.get(
        "/api/admin/subjects",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert subjs.status_code == 200
    data = {s["slug"]: s["is_enabled"] for s in subjs.json()}
    # Test 12: Biology enabled, Physics & Chemistry disabled
    assert data["biology"] is True
    assert data["physics"] is False
    assert data["chemistry"] is False


def test_student_cannot_access_admin_apis(client: TestClient):
    """Acceptance Test 11: Student cannot access admin APIs."""
    student_token = _login(client, "student@indraprasthaneet.ac.in", "Student@NA2026!")
    r = client.get(
        "/api/admin/sources",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert r.status_code == 403

    r2 = client.post(
        "/api/admin/sources/youtube",
        headers={"Authorization": f"Bearer {student_token}"},
        json={
            "subject_id": 1,
            "class_id": 1,
            "chapter_id": 1,
            "youtube_url": "https://www.youtube.com/live/Iqjkt_mNgOM",
        },
    )
    assert r2.status_code == 403


def test_student_cannot_query_disabled_subject(client: TestClient):
    """Acceptance Test 12: Physics and Chemistry remain disabled."""
    student_token = _login(client, "student@indraprasthaneet.ac.in", "Student@NA2026!")
    subjs = client.get(
        "/api/student/curriculum/subjects",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert subjs.status_code == 200
    slugs = [s["slug"] for s in subjs.json()]
    assert "biology" in slugs
    assert "physics" not in slugs
    assert "chemistry" not in slugs


def test_youtube_ssrf_validation():
    """Verify YouTube URL validation supports /live/ and blocks arbitrary SSRF URLs."""
    vid = validate_and_extract_video_id("https://www.youtube.com/live/Iqjkt_mNgOM?si=1rBhmXaEG_KMTaKz")
    assert vid == "Iqjkt_mNgOM"

    with pytest.raises(YouTubeValidationError):
        validate_and_extract_video_id("http://169.254.169.254/latest/meta-data/")

    with pytest.raises(YouTubeValidationError):
        validate_and_extract_video_id("https://evil.example.com/watch?v=Iqjkt_mNgOM")


def test_pdf_page_range_and_chunking():
    pages = parse_page_range("1-35", 200)
    assert len(pages) == 35
    assert pages[0] == 0
    assert pages[-1] == 34

    chunks = chunk_page_text(
        text="Photosynthesis is the process by which green plants synthesize food.\n\nLight reaction occurs in thylakoids.",
        page_number=1,
        content_type="text",
        max_tokens=50,
        overlap_tokens=10,
        starting_index=0,
    )
    assert len(chunks) >= 1
    assert chunks[0].page_number == 1


def test_strict_grounding_validator_and_missing_info():
    """Acceptance Test 8: Missing info & unsupported claims rejected."""
    missing = build_missing_info_lesson("Biology", "The Living World", "doubt", "What is string theory?")
    assert missing.missing_info is True
    assert missing.blocks[0].narration == MISSING_INFO_RESPONSE

    chunk = RetrievedChunk(
        chunk_id=1,
        source_id=10,
        source_title="The Living World NCERT",
        source_type="pdf",
        text_content="Binomial nomenclature was given by Carolus Linnaeus. Mangifera indica is mango.",
        content_type="text",
        page_number=6,
        timestamp_start=None,
        timestamp_end=None,
        vector_score=0.9,
        fts_score=0.8,
        combined_score=0.87,
        metadata_json={},
    )

    good_lesson = StructuredLessonSchema(
        lesson_title="Binomial Nomenclature",
        subject="Biology",
        chapter="The Living World",
        mode="doubt",
        blocks=[
            WhiteboardBlock(
                id="b1",
                type="definition",
                content="Binomial nomenclature was given by Carolus Linnaeus, e.g., Mangifera indica.",
                narration="Binomial nomenclature was introduced by Carolus Linnaeus.",
                source_refs=[
                    SourceRefItem(
                        source_id=10,
                        source_title="The Living World NCERT",
                        source_type="pdf",
                        page_number=6,
                        citation_label="The Living World NCERT (Page 6)",
                    )
                ],
            )
        ],
    )
    ok, warnings, _ = validate_lesson_grounding(good_lesson, [chunk])
    assert ok is True

    hallucinated_lesson = StructuredLessonSchema(
        lesson_title="Quantum Gravity",
        subject="Biology",
        chapter="The Living World",
        mode="doubt",
        blocks=[
            WhiteboardBlock(
                id="b1",
                type="paragraph",
                content="Gravitons mediate quantum curvature in superstring spacetime manifolds.",
                narration="Gravitons mediate quantum curvature.",
                source_refs=[],
            )
        ],
    )
    ok2, warnings2, _ = validate_lesson_grounding(hallucinated_lesson, [chunk])
    assert ok2 is False
    assert len(warnings2) > 0

