"""Summarize the documents the user saved, so what they care about is ready to read.

Runs inside the daily job while the local model is already up. Saved
documents with status ``discarded`` are skipped. A document that already has a
summary (from the digest or the "Resumir" button) is left alone.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models.ai_analysis import AIAnalysis
from database.models.document import Document
from database.models.user_library import UserLibrary
from intelligence.providers.base import LLMProvider, LLMProviderError, LLMResult
from intelligence.summarization.digest import (
    ANALYSIS_TYPE,
    DigestItem,
    source_text,
    store_summary,
    summarize_item,
)

logger = logging.getLogger(__name__)
DEFAULT_LIMIT = 20
RECENT_LIMIT = 25
RECENT_DAYS = 7


@dataclass(frozen=True, slots=True)
class LibrarySummaryStats:
    pending: int
    summarized: int
    failed: int


def _summarized_ids():
    return select(AIAnalysis.document_id).where(
        AIAnalysis.analysis_type == ANALYSIS_TYPE
    )


def summarize_library(
    session: Session, provider: LLMProvider, *, limit: int = DEFAULT_LIMIT
) -> LibrarySummaryStats:
    documents = list(
        session.scalars(
            select(Document)
            .join(UserLibrary, UserLibrary.document_id == Document.id)
            .where(
                UserLibrary.status != "discarded",
                Document.id.not_in(_summarized_ids()),
            )
            .order_by(UserLibrary.updated_at.desc())
        )
    )
    return _summarize(session, provider, documents, limit)


def summarize_recent_articles(
    session: Session,
    provider: LLMProvider,
    *,
    limit: int = RECENT_LIMIT,
    days: int = RECENT_DAYS,
) -> LibrarySummaryStats:
    """Summaries for the newest blog/newsletter articles, newest first."""
    since = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=days)
    moment = func.coalesce(Document.published_at, Document.discovered_at)
    documents = list(
        session.scalars(
            select(Document)
            .where(
                Document.content_type == "article",
                Document.status == "active",
                moment >= since,
                Document.id.not_in(_summarized_ids()),
            )
            .order_by(moment.desc())
        )
    )
    return _summarize(session, provider, documents, limit)


def _summarize(
    session: Session, provider: LLMProvider, documents: list[Document], limit: int
) -> LibrarySummaryStats:
    texts = {d.id: source_text(session, d) for d in documents}
    documents = [d for d in documents if texts[d.id]]
    batch = documents[:limit]
    items = [
        DigestItem(
            document_id=d.id,
            content_type=d.content_type,
            title=d.title,
            url=d.canonical_url,
            categories=(),
            text=texts[d.id],
        )
        for d in batch
    ]
    session.commit()  # end the read transaction before calling the model

    results: list[tuple[DigestItem, LLMResult]] = []
    failed = 0
    for item in items:
        try:
            results.append((item, summarize_item(provider, item)))
        except LLMProviderError as exc:
            logger.warning("Library summary failed for %s: %s", item.title, exc)
            failed += 1

    with session.begin():
        for item, result in results:
            store_summary(session, item.document_id, result)
    return LibrarySummaryStats(len(documents), len(results), failed)
