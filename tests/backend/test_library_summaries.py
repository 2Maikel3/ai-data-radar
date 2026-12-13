from decimal import Decimal

from sqlalchemy import func, select

from backend.app.services import library
from backend.app.services.library_summaries import summarize_library
from database.models.ai_analysis import AIAnalysis
from database.repositories.document_repository import DocumentRepository
from intelligence.providers.base import LLMProviderError, LLMResult, LLMUsage
from intelligence.summarization.digest import ANALYSIS_TYPE


class Provider:
    provider_name = "fake"
    model_name = "fake-1"

    def __init__(self, fail_for=()):
        self.fail_for = fail_for
        self.calls = 0

    def generate_json(self, *, system, prompt, schema):
        self.calls += 1
        if any(marker in prompt for marker in self.fail_for):
            raise LLMProviderError("boom")
        return LLMResult(
            data={"summary": "ok"},
            provider="fake",
            model_name="fake-1",
            usage=LLMUsage(1, 1, Decimal(0)),
        )


def add(session, title, abstract="text", status=None):
    doc = DocumentRepository(session).create(
        title=title, content_type="research", status="active", abstract=abstract
    )
    if status:
        library.set_status(session, doc.id, status)
    session.commit()
    return doc


def analyses(session):
    return session.scalar(
        select(func.count())
        .select_from(AIAnalysis)
        .where(AIAnalysis.analysis_type == ANALYSIS_TYPE)
    )


def test_only_saved_pending_documents_are_summarized(db_session):
    add(db_session, "saved", status="reading")
    add(db_session, "discarded", status="discarded")
    add(db_session, "not saved")
    add(db_session, "no text", abstract=None, status="to_review")
    provider = Provider()

    stats = summarize_library(db_session, provider)

    assert (stats.pending, stats.summarized, stats.failed) == (1, 1, 0)
    assert provider.calls == 1 and analyses(db_session) == 1


def test_second_run_does_nothing_and_failures_are_counted(db_session):
    add(db_session, "good", status="reading")
    add(db_session, "bad one", status="reading")
    provider = Provider(fail_for=("bad one",))

    first = summarize_library(db_session, provider)
    again = summarize_library(db_session, Provider(fail_for=("bad one",)))

    assert (first.summarized, first.failed) == (1, 1)
    assert (again.summarized, again.failed) == (0, 1)  # the failed one is retried
    assert analyses(db_session) == 1


def test_limit_caps_the_batch(db_session):
    for n in range(3):
        add(db_session, f"d{n}", status="reading")
    stats = summarize_library(db_session, Provider(), limit=2)
    assert (stats.pending, stats.summarized) == (3, 2)


def test_recent_articles_are_summarized_once(db_session):
    from datetime import UTC, datetime, timedelta

    from backend.app.services.library_summaries import summarize_recent_articles

    repo = DocumentRepository(db_session)
    now = datetime.now(UTC)
    for title, kind, age in [
        ("new article", "article", 1),
        ("old article", "article", 40),
        ("new paper", "research", 1),
    ]:
        repo.create(
            title=title,
            content_type=kind,
            status="active",
            abstract="text",
            published_at=now - timedelta(days=age),
        )
    db_session.commit()
    provider = Provider()

    first = summarize_recent_articles(db_session, provider)
    again = summarize_recent_articles(db_session, provider)

    assert (first.pending, first.summarized) == (1, 1)
    assert again.pending == 0
    assert provider.calls == 1
