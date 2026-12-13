"""Read-only radar endpoints. Keep logic in ``radar_queries``."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.services import library
from backend.app.services import radar_queries as queries
from backend.app.services.rag import RagService
from backend.app.services.source_health import feed_health
from backend.app.services.summarizer import OnDemandSummarizer, SummaryError
from backend.app.services.trends import entity_trends
from database.session import get_db
from intelligence.alerts.matcher import AlertsConfigError, document_authors, load_alerts
from intelligence.providers.ollama import SharedOllama
from jobs.status import read_status

router = APIRouter(prefix="/api", tags=["Radar"])

DIGEST_DIR = Path(settings.storage_dir) / "digests"
_WEEKLY_NAME = re.compile(r"\d{4}-W\d{2}\.md")
_DIGEST_NAME = re.compile(r"\d{4}-\d{2}-\d{2}\.md")

SessionDep = Annotated[Session, Depends(get_db)]

shared_ollama = SharedOllama(model_name=settings.summary_model)
_summarizer = OnDemandSummarizer(shared_ollama)
_rag = RagService(shared_ollama, settings.embedding_model)


def get_summarizer() -> OnDemandSummarizer:
    return _summarizer


SummarizerDep = Annotated[OnDemandSummarizer, Depends(get_summarizer)]


def get_rag() -> RagService:
    return _rag


RagDep = Annotated[RagService, Depends(get_rag)]


class UTCModel(BaseModel):
    """SQLite returns naive datetimes; they are stored as UTC, so say so."""

    @field_validator("*", mode="after")
    @classmethod
    def _assume_utc(cls, value):
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class CategoryOut(BaseModel):
    slug: str
    name: str


class AISummaryOut(UTCModel):
    text: str
    provider: str
    model_name: str
    created_at: datetime
    # The summary is the model's interpretation of the source text.
    kind: str = "ai_interpretation"


class NoteOut(UTCModel):
    id: UUID
    content: str
    created_at: datetime


class LibraryOut(UTCModel):
    status: str
    saved_at: datetime


class RelevanceOut(BaseModel):
    score: int
    # Each component is 0-1, or null when it cannot be computed for this item.
    components: dict[str, float | None]
    method: str = "heuristic"


class DocumentOut(UTCModel):
    id: UUID
    title: str
    content_type: str
    abstract: str | None
    has_text: bool
    url: str | None
    published_at: datetime | None
    discovered_at: datetime
    categories: list[CategoryOut]
    ai_summary: AISummaryOut | None
    library: LibraryOut | None = None
    notes: list[NoteOut] = []
    relevance: RelevanceOut | None = None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class CategoryCount(CategoryOut):
    count: int


class SourceStatusOut(UTCModel):
    name: str
    last_success_at: datetime | None
    last_run_status: str | None
    last_run_finished_at: datetime | None


class StatsOut(BaseModel):
    documents_by_type: dict[str, int]
    sources: list[SourceStatusOut]


class DigestOut(BaseModel):
    date: date
    markdown: str


def _to_out(
    item: queries.DocumentSummary, liked: set[str] | None = None
) -> DocumentOut:
    document = item.document
    summary = item.ai_summary
    relevance = queries.score_summary(item, liked or set())
    return DocumentOut(
        id=document.id,
        title=document.title,
        content_type=document.content_type,
        abstract=document.abstract,
        has_text=bool((document.abstract or "").strip()),
        url=document.canonical_url,
        published_at=document.published_at,
        discovered_at=document.discovered_at,
        categories=[CategoryOut(slug=c.slug, name=c.name) for c in item.categories],
        library=(
            LibraryOut(status=item.library.status, saved_at=item.library.saved_at)
            if item.library
            else None
        ),
        notes=[
            NoteOut(id=n.id, content=n.content, created_at=n.created_at)
            for n in item.notes
        ],
        relevance=RelevanceOut(score=relevance.score, components=relevance.components),
        ai_summary=(
            AISummaryOut(
                text=summary.structured_output.get("summary", ""),
                provider=summary.provider,
                model_name=summary.model_name,
                created_at=summary.created_at,
            )
            if summary
            else None
        ),
    )


@router.get("/documents", response_model=DocumentPage)
def list_documents(
    session: SessionDep,
    content_type: Annotated[
        str | None, Query(pattern="^(research|release|model|article)$")
    ] = None,
    category: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    library: Annotated[
        str | None,
        Query(pattern="^(any|to_review|reading|understood|implemented|discarded)$"),
    ] = None,
    sort: Annotated[str, Query(pattern="^(recent|relevance)$")] = "recent",
    limit: Annotated[int, Query(ge=1, le=queries.MAX_LIMIT)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentPage:
    items, total = queries.search_documents(
        session,
        content_type=content_type,
        category_slug=category,
        text=q,
        library_status=library,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    liked = queries.liked_topic_slugs(session)
    return DocumentPage(
        items=[_to_out(i, liked) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: UUID, session: SessionDep) -> DocumentOut:
    item = queries.get_document(session, document_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return _to_out(item, queries.liked_topic_slugs(session))


@router.post("/documents/{document_id}/summary", response_model=DocumentOut)
def summarize_document(
    document_id: UUID,
    session: SessionDep,
    summarizer: SummarizerDep,
    force: bool = False,
) -> DocumentOut:
    """Generate (or return the existing) AI summary; ``force`` makes a new one."""
    try:
        summarizer.summarize(session, document_id, force=force)
    except SummaryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    item = queries.get_document(session, document_id)
    return _to_out(item, queries.liked_topic_slugs(session))


class TrendExample(BaseModel):
    id: str
    title: str
    url: str | None


class TrendOut(BaseModel):
    name: str
    entity_type: str
    current: int
    previous: int
    delta: int
    is_new: bool
    examples: list[TrendExample]


@router.get("/trends", response_model=list[TrendOut])
def trends(
    session: SessionDep,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> list[TrendOut]:
    return [
        TrendOut(
            name=t.name,
            entity_type=t.entity_type,
            current=t.current,
            previous=t.previous,
            delta=t.delta,
            is_new=t.is_new,
            examples=[TrendExample(id=i, title=ti, url=u) for i, ti, u in t.examples],
        )
        for t in entity_trends(session, days=days)
    ]


class AlertOut(BaseModel):
    name: str
    count: int
    documents: list[DocumentOut]


@router.get("/alerts", response_model=list[AlertOut])
def alerts(
    session: SessionDep,
    days: Annotated[int, Query(ge=1, le=90)] = 14,
) -> list[AlertOut]:
    try:
        configured = load_alerts()
    except (AlertsConfigError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=f"alerts.toml: {exc}") from exc
    items = queries.documents_since(session, datetime.now(UTC) - timedelta(days=days))
    liked = queries.liked_topic_slugs(session)
    result = []
    for alert in configured:
        hits = [
            item
            for item in items
            if alert.matches(
                item.document.title,
                item.document.abstract,
                document_authors(item.document.raw_metadata),
            )
        ]
        result.append(
            AlertOut(
                name=alert.name,
                count=len(hits),
                documents=[_to_out(item, liked) for item in hits[:20]],
            )
        )
    return result


class FeedHealthOut(BaseModel):
    name: str
    items: int
    last_item_at: datetime | None
    status: str
    detail: str | None


@router.get("/sources/health", response_model=list[FeedHealthOut])
def sources_health(session: SessionDep) -> list[FeedHealthOut]:
    from ingestion.sources.feeds_config import DEFAULT_FEEDS_PATH, load_feeds

    names = [feed.name for feed in load_feeds(DEFAULT_FEEDS_PATH).feeds]
    return [
        FeedHealthOut(**vars_)
        for vars_ in (
            {
                "name": h.name,
                "items": h.items,
                "last_item_at": h.last_item_at,
                "status": h.status,
                "detail": h.detail,
            }
            for h in feed_health(session, names)
        )
    ]


class JobStatusOut(BaseModel):
    last_run_at: datetime | None
    stale: bool
    failed: list[str]
    tasks: list[dict[str, str]]


@router.get("/status", response_model=JobStatusOut)
def job_status() -> JobStatusOut:
    status = read_status(Path(settings.storage_dir))
    return JobStatusOut(
        last_run_at=status.finished_at,
        stale=status.is_stale(),
        failed=status.failed,
        tasks=status.tasks,
    )


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(session: SessionDep) -> list[CategoryCount]:
    return [
        CategoryCount(slug=c.slug, name=c.name, count=count)
        for c, count in queries.category_counts(session)
    ]


@router.get("/stats", response_model=StatsOut)
def get_stats(session: SessionDep) -> StatsOut:
    return StatsOut(
        documents_by_type=queries.type_counts(session),
        sources=[
            SourceStatusOut(
                name=s.name,
                last_success_at=s.last_success_at,
                last_run_status=s.last_run_status,
                last_run_finished_at=s.last_run_finished_at,
            )
            for s in queries.source_statuses(session)
        ],
    )


def _latest_markdown(directory: Path, name_re: re.Pattern[str]) -> tuple[str, str]:
    files = (
        sorted(p for p in directory.glob("*.md") if name_re.fullmatch(p.name))
        if directory.is_dir()
        else []
    )
    if not files:
        raise HTTPException(status_code=404, detail="No digest generated yet")
    return files[-1].stem, files[-1].read_text(encoding="utf-8")


@router.get("/digest/latest", response_model=DigestOut)
def latest_digest() -> DigestOut:
    stem, markdown = _latest_markdown(DIGEST_DIR, _DIGEST_NAME)
    return DigestOut(date=date.fromisoformat(stem), markdown=markdown)


class WeeklyDigestOut(BaseModel):
    week: str
    markdown: str


@router.get("/digest/weekly/latest", response_model=WeeklyDigestOut)
def latest_weekly_digest() -> WeeklyDigestOut:
    stem, markdown = _latest_markdown(DIGEST_DIR / "weekly", _WEEKLY_NAME)
    return WeeklyDigestOut(week=stem, markdown=markdown)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class AnswerOut(BaseModel):
    answer: str
    keywords: list[str]
    sources: list[DocumentOut]  # numbered from 1 in the order given
    cited: list[int]
    model_name: str | None
    # The answer is the model's interpretation of the sources, not a fact.
    kind: str = "ai_interpretation"


@router.post("/ask", response_model=AnswerOut)
def ask(body: AskIn, session: SessionDep, rag: RagDep) -> AnswerOut:
    """Answer a question using only the best-matching collected documents."""
    try:
        result = rag.ask(session, body.question)
    except SummaryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    liked = queries.liked_topic_slugs(session)
    return AnswerOut(
        answer=result.answer,
        keywords=result.keywords,
        sources=[_to_out(item, liked) for item in result.sources],
        cited=result.cited,
        model_name=result.model_name,
    )


class LibraryIn(BaseModel):
    status: str = Field(
        pattern="^(to_review|reading|understood|implemented|discarded)$"
    )


class NoteIn(BaseModel):
    content: str = Field(min_length=1, max_length=5000)


def _library_call(call, *args) -> None:
    try:
        call(*args)
    except library.LibraryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def _fresh(session: Session, document_id: UUID) -> DocumentOut:
    session.expire_all()
    item = queries.get_document(session, document_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return _to_out(item, queries.liked_topic_slugs(session))


@router.put("/documents/{document_id}/library", response_model=DocumentOut)
def save_to_library(
    document_id: UUID, body: LibraryIn, session: SessionDep
) -> DocumentOut:
    _library_call(library.set_status, session, document_id, body.status)
    return _fresh(session, document_id)


@router.delete("/documents/{document_id}/library", response_model=DocumentOut)
def remove_from_library(document_id: UUID, session: SessionDep) -> DocumentOut:
    _library_call(library.remove, session, document_id)
    return _fresh(session, document_id)


@router.post("/documents/{document_id}/notes", response_model=DocumentOut)
def add_note(document_id: UUID, body: NoteIn, session: SessionDep) -> DocumentOut:
    if not body.content.strip():
        raise HTTPException(status_code=422, detail="La nota está vacía")
    _library_call(library.add_note, session, document_id, body.content)
    return _fresh(session, document_id)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: UUID, session: SessionDep) -> None:
    _library_call(library.delete_note, session, note_id)
