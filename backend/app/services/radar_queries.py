"""Read-only queries behind the radar API.

Text search uses the SQLite FTS5 index (``database/fts.py``) ranked by BM25
with the title weighted above the abstract. Where the index does not exist
(tests on other engines, a future Postgres), it falls back to a literal
substring match without ranking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import column, func, literal_column, select, table
from sqlalchemy.orm import Session

from database.fts import FTS_TABLE, fts_available
from database.models.ai_analysis import AIAnalysis
from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.document_entity import DocumentEntity
from database.models.entity import Entity
from database.models.ingestion_run import IngestionRun
from database.models.note import Note
from database.models.source import Source
from database.models.user_library import UserLibrary
from intelligence.ranking.relevance import (
    DISLIKED_STATUSES,
    LIKED_STATUSES,
    Relevance,
    TopicPreferences,
    score_document,
)
from intelligence.summarization.digest import ANALYSIS_TYPE

MAX_LIMIT = 100
RELEVANCE_POOL = 2000  # newest documents considered when sorting by relevance
TITLE_WEIGHT = 5.0
ABSTRACT_WEIGHT = 1.0
MAX_QUERY_TERMS = 12

_TERM_RE = re.compile(r"\w+", re.UNICODE)

_fts = table(FTS_TABLE, column("doc_id"), column("title"), column("abstract"))


def build_fts_query(text: str) -> str | None:
    """Turn free text into a safe FTS5 query: every word must match (as a prefix).

    User input is never passed to FTS5 raw: each term is a quoted string, so
    operators like ``OR``, ``NEAR`` or ``-`` are treated as plain words.
    """
    terms = _TERM_RE.findall(text)[:MAX_QUERY_TERMS]
    if not terms:
        return None
    return " AND ".join(f'"{term}"*' for term in terms)


@dataclass(frozen=True, slots=True)
class DocumentSummary:
    document: Document
    categories: tuple[Category, ...]
    ai_summary: AIAnalysis | None
    library: UserLibrary | None = None
    notes: tuple[Note, ...] = ()
    entities: tuple[str, ...] = ()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _filtered(
    *,
    content_type: str | None,
    category_slug: str | None,
    library_status: str | None = None,
):
    statement = select(Document).where(Document.status == "active")
    if library_status:
        in_library = select(UserLibrary.document_id)
        if library_status != "any":
            in_library = in_library.where(UserLibrary.status == library_status)
        statement = statement.where(Document.id.in_(in_library))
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
    return statement


def _like_filter(statement, text: str):
    pattern = f"%{_escape_like(text.strip())}%"
    return statement.where(
        Document.title.ilike(pattern, escape="\\")
        | Document.abstract.ilike(pattern, escape="\\")
    )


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

    library = {
        e.document_id: e
        for e in session.scalars(
            select(UserLibrary).where(UserLibrary.document_id.in_(ids))
        )
    }
    notes: dict[UUID, list[Note]] = {i: [] for i in ids}
    for note in session.scalars(
        select(Note)
        .where(Note.document_id.in_(ids))
        .order_by(Note.created_at.desc(), Note.id)
    ):
        notes[note.document_id].append(note)

    entity_names: dict[UUID, list[str]] = {i: [] for i in ids}
    for document_id, name in session.execute(
        select(DocumentEntity.document_id, Entity.name)
        .join(Entity, Entity.id == DocumentEntity.entity_id)
        .where(DocumentEntity.document_id.in_(ids))
        .order_by(Entity.name)
    ):
        entity_names[document_id].append(name)

    return [
        DocumentSummary(
            d,
            tuple(categories[d.id]),
            summaries.get(d.id),
            library.get(d.id),
            tuple(notes[d.id]),
            tuple(entity_names[d.id]),
        )
        for d in documents
    ]


def search_documents(
    session: Session,
    *,
    content_type: str | None = None,
    category_slug: str | None = None,
    text: str | None = None,
    library_status: str | None = None,
    sort: str = "recent",
    limit: int = 30,
    offset: int = 0,
) -> tuple[list[DocumentSummary], int]:
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    if offset < 0:
        raise ValueError("offset cannot be negative")

    base = _filtered(
        content_type=content_type,
        category_slug=category_slug,
        library_status=library_status,
    )
    recency = func.coalesce(Document.published_at, Document.discovered_at).desc()
    order_by = [recency, Document.id.desc()]

    if text and text.strip():
        if fts_available(session.connection()):
            query = build_fts_query(text)
            if query is None:  # only punctuation: nothing can match
                return [], 0
            fts_table = literal_column(FTS_TABLE)
            score = func.bm25(fts_table, 0, TITLE_WEIGHT, ABSTRACT_WEIGHT)
            matches = (
                select(_fts.c.doc_id, score.label("score"))
                .where(fts_table.op("MATCH")(query))
                .subquery()
            )
            base = base.join(matches, matches.c.doc_id == Document.id)
            order_by = [matches.c.score.asc(), *order_by]
        else:
            base = _like_filter(base, text)

    total = session.scalar(select(func.count()).select_from(base.subquery()))
    if sort == "relevance" and not (text and text.strip()):
        candidates = _attach(
            session,
            list(session.scalars(base.order_by(*order_by).limit(RELEVANCE_POOL))),
        )
        liked = liked_topic_slugs(session)
        candidates.sort(key=lambda item: score_summary(item, liked).score, reverse=True)
        return candidates[offset : offset + limit], int(total or 0)
    documents = list(
        session.scalars(base.order_by(*order_by).offset(offset).limit(limit))
    )
    return _attach(session, documents), int(total or 0)


def documents_since(session: Session, since: datetime) -> list[DocumentSummary]:
    """Active documents published (or discovered, if undated) since ``since``."""
    moment = func.coalesce(Document.published_at, Document.discovered_at)
    documents = session.scalars(
        select(Document)
        .where(Document.status == "active", moment >= since.replace(tzinfo=None))
        .order_by(moment.desc())
    )
    return _attach(session, list(documents))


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


def retrieve_documents(
    session: Session, terms: list[str], *, limit: int = 6
) -> list[DocumentSummary]:
    """Best BM25 matches for any of ``terms`` (OR), used to ground answers.

    Unlike ``search_documents`` (every word must match), a question rarely
    shares all its words with one document, so here any word may match and
    BM25 ranks documents by how many rare words they cover.
    """
    clean = [t for term in terms for t in _TERM_RE.findall(term)][:MAX_QUERY_TERMS]
    if not clean or not fts_available(session.connection()):
        return []
    query = " OR ".join(f'"{t}"*' for t in dict.fromkeys(clean))
    fts_table = literal_column(FTS_TABLE)
    score = func.bm25(fts_table, 0, TITLE_WEIGHT, ABSTRACT_WEIGHT)
    matches = (
        select(_fts.c.doc_id, score.label("score"))
        .where(fts_table.op("MATCH")(query))
        .subquery()
    )
    documents = list(
        session.scalars(
            select(Document)
            .join(matches, matches.c.doc_id == Document.id)
            .order_by(matches.c.score.asc(), Document.id.desc())
            .limit(limit)
        )
    )
    return _attach(session, documents)


def documents_by_ids(session: Session, ids: list[str]) -> list[DocumentSummary]:
    """Documents for ``ids`` (hex or dashed UUID strings), in the order given."""
    keys = [UUID(i) for i in ids]
    found = {
        d.id: d for d in session.scalars(select(Document).where(Document.id.in_(keys)))
    }
    return _attach(session, [found[k] for k in keys if k in found])


def liked_topic_slugs(session: Session) -> set[str]:
    """Topic preferences learnt from the library (liked set with ``.disliked``)."""

    def topics(statuses: set[str]) -> set[str]:
        rows = session.execute(
            select(Category.slug)
            .join(DocumentCategory, DocumentCategory.category_id == Category.id)
            .join(UserLibrary, UserLibrary.document_id == DocumentCategory.document_id)
            .where(UserLibrary.status.in_(statuses))
            .distinct()
        )
        return {slug for (slug,) in rows}

    def entities(statuses: set[str]) -> set[str]:
        rows = session.execute(
            select(Entity.name)
            .join(DocumentEntity, DocumentEntity.entity_id == Entity.id)
            .join(UserLibrary, UserLibrary.document_id == DocumentEntity.document_id)
            .where(UserLibrary.status.in_(statuses))
            .distinct()
        )
        return {name for (name,) in rows}

    return TopicPreferences(
        topics(LIKED_STATUSES),
        topics(DISLIKED_STATUSES),
        entities(LIKED_STATUSES),
        entities(DISLIKED_STATUSES),
    )


def score_summary(item: DocumentSummary, liked: set[str]) -> Relevance:
    document = item.document
    return score_document(
        content_type=document.content_type,
        title=document.title,
        published_at=document.published_at,
        topics=[c.slug for c in item.categories],
        liked=liked,
        entities=item.entities,
    )
