"""Store the full text of short-excerpt articles as a document version + content.

Network calls happen before the database transaction. A page that fails gets a
``failed`` content row, so it is not retried on every run.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_version import DocumentVersion
from database.repositories.document_content_repository import DocumentContentRepository
from database.repositories.document_version_repository import DocumentVersionRepository
from ingestion.connectors.fulltext import FullTextClient, FullTextError

logger = logging.getLogger(__name__)
VERSION_IDENTIFIER = "fulltext-1"
SHORT_EXCERPT_CHARS = 1500
DEFAULT_LIMIT = 25


class _Fetcher(Protocol):
    def fetch_text(self, url: str) -> str: ...


@dataclass(frozen=True, slots=True)
class FullTextStats:
    pending: int
    fetched: int
    failed: int


def fetch_pending_fulltext(
    session: Session,
    client_factory: Callable[[], AbstractContextManager[_Fetcher]] = FullTextClient,
    *,
    limit: int = DEFAULT_LIMIT,
) -> FullTextStats:
    done = (
        select(DocumentVersion.document_id)
        .where(DocumentVersion.version_identifier == VERSION_IDENTIFIER)
        .scalar_subquery()
    )
    rows = session.execute(
        select(Document.id, Document.canonical_url, Document.abstract)
        .where(
            Document.content_type == "article",
            Document.canonical_url.is_not(None),
            Document.id.not_in(done),
        )
        .order_by(Document.discovered_at.desc())
    ).all()
    pending = [
        (doc_id, url)
        for doc_id, url, abstract in rows
        if len((abstract or "").strip()) < SHORT_EXCERPT_CHARS
    ]
    batch = pending[:limit]
    session.commit()  # end the read transaction before touching the network

    results: list[tuple[UUID, str | None]] = []
    with client_factory() as client:
        for doc_id, url in batch:
            try:
                results.append((doc_id, client.fetch_text(url)))
            except FullTextError as exc:
                logger.info("No full text for %s: %s", url, exc)
                results.append((doc_id, None))

    with session.begin():
        versions = DocumentVersionRepository(session)
        contents = DocumentContentRepository(session)
        for doc_id, text in results:
            version = versions.create(
                document_id=doc_id,
                version_identifier=VERSION_IDENTIFIER,
                content_hash=hashlib.sha256(text.encode()).hexdigest()
                if text
                else None,
            )
            contents.create(
                document_version_id=version.id,
                content_format="text",
                content_text=text,
                content_hash=version.content_hash,
                extraction_status="extracted" if text else "failed",
            )
    fetched = sum(1 for _, text in results if text)
    return FullTextStats(len(pending), fetched, len(results) - fetched)
