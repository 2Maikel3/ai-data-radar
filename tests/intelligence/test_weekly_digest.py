from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import radar
from backend.app.main import app
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.entities.tagger import parse_rules, tag_documents
from intelligence.summarization.weekly import build_weekly_markdown
from jobs.reports.weekly_digest import due_week

NOW = datetime(2026, 12, 13, 8, tzinfo=UTC)


def test_due_week_only_on_sunday_or_monday():
    assert due_week(date(2026, 12, 13)) == "2026-W50"  # Sunday
    assert (
        due_week(date(2026, 12, 14)) == "2026-W50"
    )  # Monday reports the week that ended
    assert due_week(date(2026, 12, 15)) is None
    assert due_week(date(2026, 12, 9)) is None


def test_weekly_markdown_has_numbers_top_and_trends(db_session):
    repo = DocumentRepository(db_session)
    repo.create(
        title="DuckDB 2.0 released",
        content_type="release",
        status="active",
        abstract="Big release of DuckDB.",
        canonical_url="https://x.example/d",
        published_at=NOW - timedelta(days=1),
    )
    repo.create(
        title="Old paper",
        content_type="research",
        status="active",
        published_at=NOW - timedelta(days=40),
    )
    tag_documents(
        db_session, parse_rules({"entity": [{"name": "DuckDB", "type": "database"}]})
    )

    text = build_weekly_markdown(db_session, now=NOW)

    assert "1 documentos nuevos (1 releases)" in text
    assert "[DuckDB 2.0 released](https://x.example/d)" in text
    assert "**Extracto de la fuente:** Big release of DuckDB." in text
    assert "**DuckDB**: 1 documentos (nuevo esta semana)" in text
    assert "Old paper" not in text


def test_empty_week(db_session):
    text = build_weekly_markdown(db_session, now=NOW)
    assert "0 documentos nuevos." in text and "Lo más relevante" not in text


def test_weekly_endpoint(db_session, tmp_path, monkeypatch):
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)
    monkeypatch.setattr(radar, "DIGEST_DIR", tmp_path)
    try:
        assert client.get("/api/digest/weekly/latest").status_code == 404
        (tmp_path / "weekly").mkdir()
        (tmp_path / "weekly" / "2026-W49.md").write_text("old")
        (tmp_path / "weekly" / "2026-W50.md").write_text("# new")
        (tmp_path / "weekly" / "notes.md").write_text("ignored")
        body = client.get("/api/digest/weekly/latest").json()
    finally:
        app.dependency_overrides.clear()
    assert body == {"week": "2026-W50", "markdown": "# new"}


@pytest.fixture(autouse=True)
def _clean():
    yield
    app.dependency_overrides.clear()
