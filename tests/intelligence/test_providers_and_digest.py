import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from database.models.ai_analysis import AIAnalysis
from database.models.ai_usage import AIUsage
from database.repositories.document_repository import DocumentRepository
from intelligence.providers.base import (
    LLMProviderError,
    LLMResult,
    LLMUsage,
)
from intelligence.providers.ollama import OllamaProvider
from intelligence.summarization.digest import (
    Digest,
    DigestItem,
    DigestLimits,
    build_digest,
    render_markdown,
)

NOW = datetime(2026, 12, 12, 8, 0, tzinfo=UTC)


def make_provider(handler):
    return OllamaProvider(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def chat_response(content, **extra):
    return httpx.Response(
        200,
        json={
            "message": {"content": content},
            "prompt_eval_count": 12,
            "eval_count": 7,
            **extra,
        },
    )


def test_ollama_generate_json_parses_and_reports_usage():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return chat_response('{"summary": "hola"}')

    result = make_provider(handler).generate_json(
        system="s", prompt="p", schema={"type": "object"}
    )

    assert result.data == {"summary": "hola"}
    assert result.usage.input_tokens == 12
    assert result.usage.output_tokens == 7
    assert result.usage.estimated_cost == Decimal(0)
    assert seen["body"]["think"] is False
    assert seen["body"]["stream"] is False
    assert seen["body"]["format"] == {"type": "object"}


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        chat_response("not json"),
        chat_response("[1, 2]"),
        httpx.Response(200, content=b"x"),
    ],
)
def test_ollama_errors_are_wrapped(response):
    provider = make_provider(lambda request: response)
    with pytest.raises(LLMProviderError):
        provider.generate_json(system="s", prompt="p", schema={})


def test_is_available_checks_installed_model():
    def with_model(request):
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})

    def without_model(request):
        return httpx.Response(200, json={"models": []})

    def down(request):
        raise httpx.ConnectError("offline")

    assert make_provider(with_model).is_available() is True
    assert make_provider(without_model).is_available() is False
    assert make_provider(down).is_available() is False


class FakeProvider:
    provider_name = "fake"
    model_name = "fake-1"

    def __init__(self, fail_for=()):
        self.fail_for = fail_for
        self.prompts = []

    def generate_json(self, *, system, prompt, schema):
        self.prompts.append(prompt)
        if any(marker in prompt for marker in self.fail_for):
            raise LLMProviderError("boom")
        return LLMResult(
            data={"summary": "  Resumen   de prueba  "},
            provider=self.provider_name,
            model_name=self.model_name,
            usage=LLMUsage(10, 5, Decimal(0)),
        )


def add_document(
    session, title, content_type, abstract="Some text.", *, raw_metadata=None, age=1
):
    document = DocumentRepository(session).create(
        title=title,
        content_type=content_type,
        status="active",
        abstract=abstract,
        canonical_url=f"https://example.com/{title}",
        raw_metadata=raw_metadata,
        published_at=NOW - timedelta(hours=age),
    )
    document.discovered_at = NOW - timedelta(hours=age)
    session.flush()
    return document


def run_digest(session, provider, **kwargs):
    return build_digest(
        session,
        provider,
        since=NOW - timedelta(hours=36),
        day=date(2026, 12, 12),
        **kwargs,
    )


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_digest_summarizes_and_records_analysis_and_usage(db_session):
    add_document(db_session, "paper", "research")

    digest = run_digest(db_session, FakeProvider())

    assert [i.summary for i in digest.items] == ["Resumen de prueba"]
    assert digest.ai_model == "fake/fake-1"
    analysis = db_session.scalar(select(AIAnalysis))
    assert analysis.analysis_type == "digest_summary"
    assert analysis.prompt_version == "digest-summary-v1"
    assert analysis.structured_output == {"summary": "Resumen de prueba"}
    usage = db_session.scalar(select(AIUsage))
    assert (usage.input_tokens, usage.output_tokens) == (10, 5)
    assert usage.estimated_cost == Decimal(0)


def test_documents_are_not_summarized_twice(db_session):
    add_document(db_session, "paper", "research")
    run_digest(db_session, FakeProvider())

    second = run_digest(db_session, FakeProvider())

    assert second.items == []
    assert count(db_session, AIAnalysis) == 1


def test_digest_applies_quotas_window_and_skips_prereleases(db_session):
    for index in range(4):
        add_document(db_session, f"paper{index}", "research", age=index + 1)
    add_document(db_session, "old", "research", age=100)
    add_document(db_session, "rc", "release", raw_metadata={"prerelease": True})
    add_document(db_session, "stable", "release")

    digest = run_digest(db_session, FakeProvider(), limits=DigestLimits(research=2))

    titles = [i.title for i in digest.items]
    assert titles == ["paper0", "paper1", "stable"]


def test_documents_without_text_are_never_summarized(db_session):
    add_document(db_session, "empty", "release", abstract=None)
    provider = FakeProvider()

    digest = run_digest(db_session, provider)

    assert provider.prompts == []
    assert digest.items[0].summary is None
    assert count(db_session, AIAnalysis) == 0


def test_one_model_failure_does_not_lose_the_rest(db_session):
    add_document(db_session, "good", "research", age=1)
    add_document(db_session, "bad", "research", abstract="BADTEXT", age=2)

    digest = run_digest(db_session, FakeProvider(fail_for=("BADTEXT",)))

    assert digest.ai_failures == 1
    assert {i.title: i.summary for i in digest.items} == {
        "good": "Resumen de prueba",
        "bad": None,
    }
    assert count(db_session, AIAnalysis) == 1


def test_digest_without_provider_still_lists_items(db_session):
    add_document(db_session, "paper", "research")

    digest = run_digest(db_session, None)

    assert digest.ai_model is None
    assert digest.items[0].summary is None
    assert count(db_session, AIAnalysis) == 0
    markdown = render_markdown(digest)
    assert "Sin resúmenes de IA" in markdown
    assert "Extracto de la fuente" in markdown


def test_render_markdown_labels_ai_summaries_and_handles_empty():
    digest = Digest(day=date(2026, 12, 12), ai_model="ollama/qwen3:8b")
    assert "No hay novedades" in render_markdown(digest)

    digest.items.append(
        DigestItem(
            document_id=None,
            content_type="research",
            title="A paper",
            url="https://arxiv.org/abs/1",
            categories=("Machine Learning",),
            text="text",
            summary="Un resumen.",
        )
    )
    markdown = render_markdown(digest)
    assert "[A paper](https://arxiv.org/abs/1)" in markdown
    assert "**Resumen (IA):** Un resumen." in markdown
    assert "sin revisión por pares" in markdown
    assert "Temas: Machine Learning" in markdown


def test_ollama_server_leaves_a_running_server_alone(monkeypatch):
    from intelligence.providers import ollama as module

    started = []
    monkeypatch.setattr(module.subprocess, "Popen", lambda *a, **k: started.append(a))
    server = module.OllamaServer(executable="/bin/true")
    monkeypatch.setattr(server, "_is_up", lambda: True)

    assert server.start() is True
    server.stop()
    assert started == []


def test_ollama_server_without_executable_cannot_start(monkeypatch):
    from intelligence.providers import ollama as module

    server = module.OllamaServer(executable=None)
    server.executable = None
    monkeypatch.setattr(server, "_is_up", lambda: False)

    assert server.start() is False


def test_ollama_server_starts_and_stops_its_own_process(monkeypatch):
    from intelligence.providers import ollama as module

    class FakeProcess:
        terminated = False

        def poll(self):
            return 0 if self.terminated else None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            return 0

    process = FakeProcess()
    monkeypatch.setattr(module.subprocess, "Popen", lambda *a, **k: process)
    server = module.OllamaServer(executable="/bin/ollama", startup_timeout=2)
    answers = iter([False, True])
    monkeypatch.setattr(server, "_is_up", lambda: next(answers))
    monkeypatch.setattr(module.time, "sleep", lambda s: None)

    assert server.start() is True
    server.stop()
    assert process.terminated is True


def test_shared_ollama_serializes_and_stops_after_idle(monkeypatch):
    from intelligence.providers import ollama as module

    events = []

    class FakeServer:
        def start(self):
            events.append("start")
            return True

        def stop(self):
            events.append("stop")

    monkeypatch.setattr(module.OllamaProvider, "is_available", lambda self: True)
    shared = module.SharedOllama(idle_seconds=0.05, server=FakeServer())

    with shared.provider() as provider:
        assert provider.model_name == module.DEFAULT_MODEL
        assert events == ["start"]

    import time

    time.sleep(0.3)
    assert events == ["start", "stop"]


def test_shared_ollama_reports_missing_model(monkeypatch):
    from intelligence.providers import ollama as module

    class FakeServer:
        def start(self):
            return True

        def stop(self):
            pass

    monkeypatch.setattr(module.OllamaProvider, "is_available", lambda self: False)
    shared = module.SharedOllama(idle_seconds=60, server=FakeServer())

    with pytest.raises(LLMProviderError, match="no está instalado"), shared.provider():
        pass
    shared.shutdown()
