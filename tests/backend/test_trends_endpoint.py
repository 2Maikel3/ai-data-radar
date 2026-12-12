from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.entities.tagger import parse_rules, tag_documents


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_trends_endpoint(client, db_session):
    DocumentRepository(db_session).create(
        title="DuckDB is fast",
        content_type="article",
        status="active",
        canonical_url="https://x.example/a",
        published_at=datetime.now(UTC),
    )
    tag_documents(
        db_session, parse_rules({"entity": [{"name": "DuckDB", "type": "database"}]})
    )

    body = client.get("/api/trends?days=7").json()

    assert body[0]["name"] == "DuckDB" and body[0]["current"] == 1 and body[0]["is_new"]
    assert body[0]["examples"][0]["url"] == "https://x.example/a"
    assert client.get("/api/trends?days=0").status_code == 422
