from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import radar
from backend.app.main import app
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.alerts.matcher import (
    AlertsConfigError,
    document_authors,
    load_alerts,
    parse_alerts,
)

ALERTS = parse_alerts(
    {
        "alert": [
            {"name": "rag", "keywords": ["RAG", "vector search"]},
            {"name": "people", "authors": ["Yann LeCun"]},
        ]
    }
)


def test_keywords_are_whole_words_in_title_or_abstract():
    rag = ALERTS[0]
    assert rag.matches("Better RAG pipelines", None, [])
    assert rag.matches("Something", "uses Vector Search at scale", [])
    assert not rag.matches("Garage sale", "storage and dragging", [])


def test_authors_match_partially_and_case_insensitively():
    people = ALERTS[1]
    assert people.matches("x", None, ["Y. Ng", "yann lecun"])
    assert not people.matches(
        "Yann LeCun is mentioned only in the title", None, ["Someone"]
    )


def test_author_extraction_from_each_source_shape():
    assert document_authors({"authors": ["A", "B"]}) == ["A", "B"]
    assert document_authors({"author": "C"}) == ["C"]
    assert document_authors({"author_login": "octo"}) == ["octo"]
    assert document_authors(None) == []


def test_bad_config_and_missing_file(tmp_path):
    with pytest.raises(AlertsConfigError):
        parse_alerts({"alert": [{"name": "empty"}]})
    with pytest.raises(AlertsConfigError):
        parse_alerts({"alert": [{"name": "x", "keywords": [""]}]})
    assert load_alerts(tmp_path / "nope.toml") == []


def test_alerts_endpoint(db_session, tmp_path, monkeypatch):
    repo = DocumentRepository(db_session)
    now = datetime.now(UTC)
    repo.create(
        title="RAG at scale",
        content_type="research",
        status="active",
        raw_metadata={"authors": ["Yann LeCun"]},
        published_at=now,
    )
    repo.create(
        title="Old RAG",
        content_type="research",
        status="active",
        published_at=now - timedelta(days=60),
    )
    config = tmp_path / "alerts.toml"
    config.write_text(
        '[[alert]]\nname = "rag"\nkeywords = ["RAG"]\n[[alert]]\nname = "p"\nauthors = ["lecun"]\n'
    )
    monkeypatch.setattr("intelligence.alerts.matcher.DEFAULT_ALERTS_PATH", config)
    monkeypatch.setattr(radar, "load_alerts", lambda: load_alerts(config))
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        body = TestClient(app).get("/api/alerts?days=14").json()
    finally:
        app.dependency_overrides.clear()

    assert [(a["name"], a["count"]) for a in body] == [("rag", 1), ("p", 1)]
    assert body[0]["documents"][0]["title"] == "RAG at scale"
