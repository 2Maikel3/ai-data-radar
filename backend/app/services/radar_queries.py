"""Read-only queries behind the radar API.

Plain LIKE search for now; SQLite FTS5 is planned (see docs/ARCHITECTURE.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models.ai_analysis import AIAnalysis
from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.ingestion_run import IngestionRun
from database.models.source import Source
from intelligence.summarization.digest import ANALYSIS_TYPE

MAX_LIMIT = 100


@dataclass(frozen=True, slots=True)
class DocumentSummary:
    document: Document
    categories: tuple[Category, ...]
    ai_summary: AIAnalysis | None


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _filtered(
    *,
    content_type: str | None,
    category_slug: str | None,
    text: str | None,
):
    statement = select(Document).where(Document.status == "active")
    if content_type:
        statement = statement.where(Document.content_type == content_type)
    if category_slug:
        statement = statement.where(
            Document.id.in_(
                select(DocumentCategory.document_id)
                .join(Category, Category.id == DocumentCategory.category_id)
                .where(Category.slug == category_slug)
            )
        )
    if text and text.strip():
        pattern = f"%{_escape_like(text.strip())}%"
        statement = statement.where(
            Document.title.ilike(pattern, escape="\\")
            | Document.abstract.ilike(pattern, escape="\\")
        )
    return statement


def _attach(session: Session, documents: list[Document]) -> list[DocumentSummary]:
    if not documents:
        return []
    ids = [d.id for d in documents]

    categories: dict[UUID, list[Category]] = {i: [] for i in ids}
    rows = session.execute(
        select(DocumentCategory.document_id, Category)
        .join(Category, Category.id == DocumentCategory.category_id)
        .where(DocumentCategory.document_id.in_(ids))
        .order_by(Category.name)
    )
    for document_id, category in rows:
        categories[document_id].append(category)

    summaries: dict[UUID, AIAnalysis] = {}
    analyses = session.scalars(
        select(AIAnalysis)
        .where(
            AIAnalysis.document_id.in_(ids),
            AIAnalysis.analysis_type == ANALYSIS_TYPE,
        )
        .order_by(AIAnalysis.created_at.asc())
    )
    for analysis in analyses:  # later rows overwrite earlier: latest wins
        summaries[analysis.document_id] = analysis

    return [
        DocumentSummary(d, tuple(categories[d.id]), summaries.get(d.id))
        for d in documents
    ]


def search_documents(
    session: Session,
    *,
    content_type: str | None = None,
    category_slug: str | None = None,
    text: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> tuple[list[DocumentSummary], int]:
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if offset < 0:
        raise ValueError("offset cannot be negative")

    base = _filtered(content_type=content_type, category_slug=category_slug, text=text)
    total = session.scalar(select(func.count()).select_from(base.subquery()))
    documents = list(
        session.scalars(
            base.order_by(
                func.coalesce(Document.published_at, Document.discovered_at).desc(),
                Document.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
    )
    return _attach(session, documents), int(total or 0)


def get_document(session: Session, document_id: UUID) -> DocumentSummary | None:
    document = session.get(Document, document_id)
    if document is None:
        return None
    return _attach(session, [document])[0]


def category_counts(session: Session) -> list[tuple[Category, int]]:
    rows = session.execute(
        select(Category, func.count(DocumentCategory.document_id))
        .outerjoin(DocumentCategory, DocumentCategory.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.name)
    )
    return [(category, int(count)) for category, count in rows]


def type_counts(session: Session) -> dict[str, int]:
    rows = session.execute(
        select(Document.content_type, func.count())
        .where(Document.status == "active")
        .group_by(Document.content_type)
    )
    return {content_type: int(count) for content_type, count in rows}


@dataclass(frozen=True, slots=True)
class SourceStatus:
    name: str
    last_success_at: datetime | None
    last_run_status: str | None
    last_run_finished_at: datetime | None


def source_statuses(session: Session) -> list[SourceStatus]:
    result = []
    for source in session.scalars(select(Source).order_by(Source.name)):
        run = session.scalar(
            select(IngestionRun)
            .where(IngestionRun.source_id == source.id)
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        )
        result.append(
            SourceStatus(
                name=source.name,
                last_success_at=source.last_success_at,
                last_run_status=run.status if run else None,
                last_run_finished_at=run.finished_at if run else None,
            )
        )
    return result
