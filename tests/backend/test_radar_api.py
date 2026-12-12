from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import radar
from backend.app.main import app
from database.repositories.ai_analysis_repository import AIAnalysisRepository
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.classification.rule_based import TaxonomyAssigner
from intelligence.summarization.digest import (
    ANALYSIS_TYPE,
    PROMPT_VERSION,
    SCHEMA_VERSION,
)

NOW = datetime(2026, 12, 12, 8, 0, tzinfo=UTC)


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def add_document(session, title, content_type, *, abstract=None, slugs=(), age=1):
    document = DocumentRepository(session).create(
        title=title,
        content_type=content_type,
        status="active",
        abstract=abstract,
        canonical_url=f"https://example.com/{title}",
        published_at=NOW - timedelta(hours=age),
    )
    TaxonomyAssigner(session, "test").assign(document.id, slugs)
    return document


def test_list_documents_filters_and_paginates(client, db_session):
    add_document(db_session, "alpha", "research", slugs=["machine-learning"], age=1)
    add_document(db_session, "beta", "research", slugs=["computer-vision"], age=2)
    add_document(db_session, "gamma", "release", slugs=["machine-learning"], age=3)

    everything = client.get("/api/documents").json()
    assert everything["total"] == 3
    assert [i["title"] for i in everything["items"]] == ["alpha", "beta", "gamma"]

    research = client.get("/api/documents", params={"content_type": "research"}).json()
    assert research["total"] == 2

    ml = client.get("/api/documents", params={"category": "machine-learning"}).json()
    assert [i["title"] for i in ml["items"]] == ["alpha", "gamma"]
    assert ml["items"][0]["categories"] == [
        {"slug": "machine-learning", "name": "Machine Learning"}
    ]

    page = client.get("/api/documents", params={"limit": 1, "offset": 1}).json()
    assert [i["title"] for i in page["items"]] == ["beta"]
    assert page["total"] == 3


def test_search_text_is_literal_not_a_pattern(client, db_session):
    add_document(db_session, "100% accurate", "research", abstract="a_b")
    add_document(db_session, "other", "research", abstract="axb")

    percent = client.get("/api/documents", params={"q": "100%"}).json()
    underscore = client.get("/api/documents", params={"q": "a_b"}).json()

    assert [i["title"] for i in percent["items"]] == ["100% accurate"]
    assert [i["title"] for i in underscore["items"]] == ["100% accurate"]


def test_invalid_parameters_are_rejected(client):
    assert client.get("/api/documents", params={"content_type": "x"}).status_code == 422
    assert client.get("/api/documents", params={"limit": 0}).status_code == 422
    assert client.get("/api/documents", params={"limit": 101}).status_code == 422


def test_ai_summary_is_labelled_as_interpretation(client, db_session):
    document = add_document(db_session, "paper", "research")
    AIAnalysisRepository(db_session).create(
        document_id=document.id,
        analysis_type=ANALYSIS_TYPE,
        provider="ollama",
        model_name="qwen3:8b",
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        structured_output={"summary": "Un resumen."},
    )

    body = client.get(f"/api/documents/{document.id}").json()

    assert body["ai_summary"]["text"] == "Un resumen."
    assert body["ai_summary"]["kind"] == "ai_interpretation"
    assert body["ai_summary"]["model_name"] == "qwen3:8b"


def test_unknown_document_is_404(client):
    response = client.get("/api/documents/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_categories_and_stats(client, db_session):
    add_document(db_session, "a", "research", slugs=["machine-learning"])
    add_document(db_session, "b", "model")

    counts = {c["slug"]: c["count"] for c in client.get("/api/categories").json()}
    assert counts["machine-learning"] == 1
    assert counts["databases"] == 0

    stats = client.get("/api/stats").json()
    assert stats["documents_by_type"] == {"research": 1, "model": 1}
    assert stats["sources"] == []


def test_latest_digest(client, tmp_path, monkeypatch):
    monkeypatch.setattr(radar, "DIGEST_DIR", tmp_path / "missing")
    assert client.get("/api/digest/latest").status_code == 404

    monkeypatch.setattr(radar, "DIGEST_DIR", tmp_path)
    (tmp_path / "2026-12-11.md").write_text("old", encoding="utf-8")
    (tmp_path / "2026-12-12.md").write_text("# new", encoding="utf-8")
    (tmp_path / "notes.md").write_text("ignored", encoding="utf-8")

    body = client.get("/api/digest/latest").json()
    assert body == {"date": "2026-12-12", "markdown": "# new"}


def test_naive_datetimes_are_serialized_as_utc(client, db_session):
    add_document(db_session, "paper", "research")
    db_session.expire_all()

    item = client.get("/api/documents").json()["items"][0]

    assert item["discovered_at"].endswith(("Z", "+00:00"))
