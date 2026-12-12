from contextlib import contextmanager
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app.api.routes.radar import get_summarizer
from backend.app.main import app
from backend.app.services.summarizer import OnDemandSummarizer
from database.models.ai_analysis import AIAnalysis
from database.models.ai_usage import AIUsage
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.providers.base import LLMProviderError, LLMResult, LLMUsage


class FakeProvider:
    provider_name = "fake"
    model_name = "fake-1"

    def __init__(self):
        self.calls = 0

    def generate_json(self, *, system, prompt, schema):
        self.calls += 1
        return LLMResult(
            data={"summary": f"Resumen número {self.calls}"},
            provider=self.provider_name,
            model_name=self.model_name,
            usage=LLMUsage(10, 4, Decimal(0)),
        )


class FakeSource:
    def __init__(self, *, available=True):
        self.available = available
        self.provider_obj = FakeProvider()

    @contextmanager
    def provider(self):
        if not self.available:
            raise LLMProviderError("Ollama no disponible")
        yield self.provider_obj


@pytest.fixture
def source():
    return FakeSource()


@pytest.fixture
def client(db_session, source):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_summarizer] = lambda: OnDemandSummarizer(source)
    yield TestClient(app)
    app.dependency_overrides.clear()


def add_document(session, abstract="Some text to summarize."):
    return DocumentRepository(session).create(
        title="paper",
        content_type="research",
        status="active",
        abstract=abstract,
    )


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_summary_is_generated_stored_and_labelled(client, db_session, source):
    document = add_document(db_session)

    response = client.post(f"/api/documents/{document.id}/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["ai_summary"]["text"] == "Resumen número 1"
    assert body["ai_summary"]["kind"] == "ai_interpretation"
    assert body["ai_summary"]["model_name"] == "fake-1"
    assert count(db_session, AIAnalysis) == 1
    assert count(db_session, AIUsage) == 1


def test_second_click_returns_existing_summary_without_calling_the_model(
    client, db_session, source
):
    document = add_document(db_session)
    client.post(f"/api/documents/{document.id}/summary")

    again = client.post(f"/api/documents/{document.id}/summary").json()

    assert again["ai_summary"]["text"] == "Resumen número 1"
    assert source.provider_obj.calls == 1
    assert count(db_session, AIAnalysis) == 1


def test_force_regenerates_and_keeps_history(client, db_session, source):
    document = add_document(db_session)
    client.post(f"/api/documents/{document.id}/summary")

    forced = client.post(f"/api/documents/{document.id}/summary?force=true").json()

    assert forced["ai_summary"]["text"] == "Resumen número 2"
    assert count(db_session, AIAnalysis) == 2


def test_document_without_text_is_never_summarized(client, db_session, source):
    document = add_document(db_session, abstract=None)

    response = client.post(f"/api/documents/{document.id}/summary")

    assert response.status_code == 422
    assert source.provider_obj.calls == 0
    assert count(db_session, AIAnalysis) == 0


def test_unknown_document_is_404(client):
    response = client.post(
        "/api/documents/00000000-0000-0000-0000-000000000000/summary"
    )
    assert response.status_code == 404


def test_unavailable_model_gives_503_and_stores_nothing(client, db_session, source):
    document = add_document(db_session)
    source.available = False

    response = client.post(f"/api/documents/{document.id}/summary")

    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]
    assert count(db_session, AIAnalysis) == 0


def test_documents_report_whether_they_have_text(client, db_session):
    with_text = add_document(db_session)
    without = add_document(db_session, abstract="  ")

    assert client.get(f"/api/documents/{with_text.id}").json()["has_text"] is True
    assert client.get(f"/api/documents/{without.id}").json()["has_text"] is False
