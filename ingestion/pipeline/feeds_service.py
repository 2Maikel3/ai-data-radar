"""Persist blog, newsletter and Hacker News items as ``article`` documents.

Network access happens in :func:`fetch_feed_batches` / :func:`fetch_hn_batches`
*before* the persistence transaction. A feed that fails is reported and
skipped; the others still persist.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from database.repositories.document_identifier_repository import (
    DocumentIdentifierRepository,
)
from database.repositories.document_repository import DocumentRepository
from database.repositories.document_source_repository import DocumentSourceRepository
from database.repositories.ingestion_run_repository import IngestionRunRepository
from database.repositories.source_repository import SourceRepository
from ingestion.connectors.feeds import FeedClient, FeedItem, HackerNewsClient
from ingestion.sources.feeds_config import FeedSpec, HackerNewsQuery
from intelligence.classification.rule_based import TaxonomyAssigner

IDENTIFIER_TYPE = "url"
MAX_URL_CHARS = 512
CLASSIFICATION_METHOD = "feed_mapping"

Batch = tuple[tuple[str, ...], list[FeedItem]]  # (categories, items)


class _FeedFetcher(Protocol):
    def fetch(self, name: str, url: str, *, limit: int = 15) -> list[FeedItem]: ...


class _HnFetcher(Protocol):
    def search(
        self, query: str, *, min_points: int = 100, days: int = 7, limit: int = 20
    ) -> list[FeedItem]: ...


def fetch_feed_batches(
    feeds: Sequence[FeedSpec],
    client_factory: Callable[[], AbstractContextManager[_FeedFetcher]] = FeedClient,
) -> tuple[list[Batch], list[str]]:
    batches: list[Batch] = []
    errors: list[str] = []
    with client_factory() as client:
        for feed in feeds:
            try:
                batches.append((feed.categories, client.fetch(feed.name, feed.url)))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{feed.name}: {exc}")
    return batches, errors


def fetch_hn_batches(
    queries: Sequence[HackerNewsQuery],
    client_factory: Callable[[], AbstractContextManager[_HnFetcher]] = HackerNewsClient,
) -> tuple[list[Batch], list[str]]:
    batches: list[Batch] = []
    errors: list[str] = []
    with client_factory() as client:
        for query in queries:
            try:
                items = client.search(query.query, min_points=query.min_points)
                batches.append((query.categories, items))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"HN {query.query}: {exc}")
    return batches, errors


@dataclass(frozen=True, slots=True)
class ArticleIngestionResult:
    run_id: UUID
    status: str  # completed | partial | failed
    items_discovered: int
    items_created: int
    items_updated: int
    items_skipped: int
    error_message: str | None = None


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class ArticleIngestionService:
    def __init__(
        self,
        session: Session,
        *,
        source_name: str,
        connector_type: str,
        base_url: str | None,
    ) -> None:
        self.session = session
        self.source_name = source_name
        self.connector_type = connector_type
        self.base_url = base_url
        self.sources = SourceRepository(session)
        self.runs = IngestionRunRepository(session)
        self.documents = DocumentRepository(session)
        self.identifiers = DocumentIdentifierRepository(session)
        self.observations = DocumentSourceRepository(session)

    def run(
        self, batches: Sequence[Batch], errors: Sequence[str] = ()
    ) -> ArticleIngestionResult:
        source = self._get_or_create_source()
        self.session.commit()
        run = self.runs.create(source_id=source.id)
        self.session.commit()

        discovered = sum(len(items) for _, items in batches)
        error_message = "; ".join(errors)[:2000] or None
        if errors and not batches:
            return self._finish(run.id, "failed", discovered, {}, error_message)

        counts = {"items_created": 0, "items_updated": 0, "items_skipped": 0}
        try:
            with self.session.begin():
                assigner = TaxonomyAssigner(self.session, CLASSIFICATION_METHOD)
                seen: set[str] = set()
                for categories, items in batches:
                    for item in items:
                        if item.url in seen or len(item.url) > MAX_URL_CHARS:
                            counts["items_skipped"] += 1
                            continue
                        seen.add(item.url)
                        counts[
                            self._persist(source.id, item, categories, assigner)
                        ] += 1
                self.sources.update(source.id, last_success_at=datetime.now(UTC))
                status = "partial" if errors else "completed"
                self.runs.finish(
                    run.id,
                    status=status,
                    items_discovered=discovered,
                    error_message=error_message,
                    **counts,
                )
        except Exception as exc:  # noqa: BLE001
            self.session.rollback()
            message = (str(exc).strip() or exc.__class__.__name__)[:2000]
            return self._finish(run.id, "failed", discovered, {}, message)

        return ArticleIngestionResult(
            run.id, status, discovered, error_message=error_message, **counts
        )

    def _finish(
        self,
        run_id: UUID,
        status: str,
        discovered: int,
        counts: dict[str, int],
        error_message: str | None,
    ) -> ArticleIngestionResult:
        zero = {"items_created": 0, "items_updated": 0, "items_skipped": 0}
        with self.session.begin():
            self.runs.finish(
                run_id,
                status=status,
                items_discovered=discovered,
                error_message=error_message,
                **zero,
            )
        return ArticleIngestionResult(
            run_id, status, discovered, error_message=error_message, **zero
        )

    def _persist(
        self,
        source_id: UUID,
        item: FeedItem,
        categories: tuple[str, ...],
        assigner: TaxonomyAssigner,
    ) -> str:
        document = self.identifiers.get_document_by_identifier(
            identifier_type=IDENTIFIER_TYPE, identifier_value=item.url
        )
        is_new = document is None
        fields = {
            "title": item.title,
            "abstract": item.summary,
            "canonical_url": item.url,
            "published_at": item.published_at,
        }
        changed = False
        if is_new:
            document = self.documents.create(
                content_type="article",
                status="active",
                raw_metadata=item.stable_metadata(),
                **fields,
            )
            self.identifiers.create(
                document_id=document.id,
                identifier_type=IDENTIFIER_TYPE,
                identifier_value=item.url,
            )
        else:
            changes = {
                field: value
                for field, value in fields.items()
                if (
                    _as_utc(getattr(document, field)) != _as_utc(value)
                    if isinstance(value, datetime)
                    else getattr(document, field) != value
                )
            }
            if changes:
                self.documents.update(document.id, **changes)
            changed = bool(changes)

        observation = self.observations.get_by_source_external_id(
            source_id=source_id, external_id=item.url
        )
        if observation is None:
            self.observations.create(
                document_id=document.id,
                source_id=source_id,
                external_id=item.url,
                source_url=item.url,
                source_metadata=item.observation_metadata(),
            )
        else:
            self.observations.refresh_observation(
                observation.id,
                source_url=item.url,
                source_metadata=item.observation_metadata(),
            )

        reclassified = assigner.assign(document.id, categories)
        if is_new:
            return "items_created"
        return "items_updated" if changed or reclassified else "items_skipped"

    def _get_or_create_source(self):
        for source in self.sources.list_sources(limit=1000):
            if source.connector_type == self.connector_type:
                return source
        return self.sources.create(
            name=self.source_name,
            source_type="feed",
            connector_type=self.connector_type,
            base_url=self.base_url,
            configuration={},
        )
