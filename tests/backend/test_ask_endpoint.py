from contextlib import contextmanager
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes.radar import get_rag
from backend.app.main import app
from backend.app.services.rag import NO_INFO, RagService
from database.repositories.document_repository import DocumentRepository
from database.session import get_db
from intelligence.providers.base import LLMProviderError, LLMResult, LLMUsage


class FakeProvider:
    provider_name = "fake"
    model_name = "fake-1"

    def __init__(self, answer):
        self.answer = answer
        self.prompts = []

    def generate_json(self, *, system, prompt, schema):
        self.prompts.append(prompt)
        if "keywords" in schema["properties"]:
            data = {"keywords": ["quantization", "llm"]}
        else:
            data = self.answer
        return LLMResult(data, "fake", "fake-1", LLMUsage(1, 1, Decimal(0)))


class FakeSource:
    def __init__(self, answer=None, available=True):
        self.provider_obj = FakeProvider(
            answer or {"related": True, "answer": "x [1]", "sources": [1]}
        )
        self.available = available

    @contextmanager
    def provider(self):
        if not self.available:
            raise LLMProviderError("Ollama no disponible")
        yield self.provider_obj


def make_client(db_session, source):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_rag] = lambda: RagService(source)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear():
    yield
    app.dependency_overrides.clear()


def add(session, title, abstract):
    return DocumentRepository(session).create(
        title=title, content_type="research", status="active", abstract=abstract
    )


def test_answer_is_grounded_in_retrieved_documents(db_session):
    add(db_session, "Fast LLM quantization", "We quantize large language models.")
    add(db_session, "Cooking pasta", "Boil water for ten minutes.")
    source = FakeSource(
        {"related": True, "answer": "Se cuantiza [1].", "sources": [1, 9]}
    )
    client = make_client(db_session, source)

    body = client.post(
        "/api/ask", json={"question": "¿Hay algo de cuantización?"}
    ).json()

    assert body["answer"] == "Se cuantiza [1]."
    assert [s["title"] for s in body["sources"]] == ["Fast LLM quantization"]
    assert body["cited"] == [1]  # invented source 9 is dropped
    assert body["kind"] == "ai_interpretation"
    assert "Boil water" not in source.provider_obj.prompts[-1]


def test_no_matching_documents_does_not_call_the_model_to_answer(db_session):
    add(db_session, "Cooking pasta", "Boil water for ten minutes.")
    source = FakeSource()
    client = make_client(db_session, source)

    body = client.post("/api/ask", json={"question": "quantization of llm"}).json()

    assert body["answer"] == NO_INFO
    assert body["sources"] == []
    assert len(source.provider_obj.prompts) == 1  # only the keywords call


def test_model_unavailable_returns_503(db_session):
    client = make_client(db_session, FakeSource(available=False))

    response = client.post("/api/ask", json={"question": "quantization of llm"})

    assert response.status_code == 503


def test_short_question_is_rejected(db_session):
    client = make_client(db_session, FakeSource())

    assert client.post("/api/ask", json={"question": "a"}).status_code == 422


def test_no_info_answer_returns_no_sources(db_session):
    add(db_session, "Fast LLM quantization", "We quantize large language models.")
    source = FakeSource({"related": False, "answer": "", "sources": [1]})
    client = make_client(db_session, source)

    body = client.post("/api/ask", json={"question": "quantization of llm"}).json()

    assert body["sources"] == [] and body["cited"] == []
