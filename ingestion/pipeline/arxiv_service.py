"""Application service that persists arXiv search results."""

from __future__ import annotations

from collections.abc import Callable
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
from database.repositories.document_source_repository import (
    DocumentSourceRepository,
)
from database.repositories.document_version_repository import (
    DocumentVersionRepository,
)
from database.repositories.ingestion_run_repository import (
    IngestionRunRepository,
)
from database.repositories.source_repository import SourceRepository
from ingestion.connectors.arxiv import ArxivClient, ArxivRecord
from intelligence.classification.arxiv_classifier import ArxivCategoryClassifier


class ArxivSearchClient(Protocol):
    """Minimal interface required from the arXiv connector."""

    def search(
        self,
        *,
        search_query: str,
        max_results: int,
        sort_by: str,
        sort_order: str,
    ) -> list[ArxivRecord]: ...


@dataclass(frozen=True, slots=True)
class ArxivIngestionResult:
    """Summary of one arXiv ingestion execution."""

    run_id: UUID
    source_id: UUID
    status: str
    items_discovered: int
    items_created: int
    items_updated: int
    items_skipped: int
    error_message: str | None = None


class ArxivIngestionService:
    """Fetch arXiv records and persist them with provenance and version history.

    The service owns transaction boundaries. Pass it a dedicated SQLAlchemy
    Session; it commits the source and running record before making the
    external request, then commits all document changes atomically.
    """

    SOURCE_NAME = "arXiv"
    SOURCE_TYPE = "academic_repository"
    CONNECTOR_TYPE = "arxiv"
    BASE_URL = "https://arxiv.org"
    IDENTIFIER_TYPE = "arxiv"

    def __init__(
        self,
        session: Session,
        client_factory: Callable[
            [], AbstractContextManager[ArxivSearchClient]
        ] = ArxivClient,
    ) -> None:
        self.session = session
        self.client_factory = client_factory

        self.sources = SourceRepository(session)
        self.runs = IngestionRunRepository(session)
        self.documents = DocumentRepository(session)
        self.identifiers = DocumentIdentifierRepository(session)
        self.observations = DocumentSourceRepository(session)
        self.versions = DocumentVersionRepository(session)

    def run(
        self,
        *,
        search_query: str,
        max_results: int = 50,
        sort_by: str = "submittedDate",
        sort_order: str = "descending",
    ) -> ArxivIngestionResult:
        """Execute one search and persist its results.

        A failed external request or persistence operation is recorded as a
        failed ingestion run. The method returns that failed result rather
        than hiding the failure: inspect ``status`` and ``error_message``.
        """
        if not search_query.strip():
            raise ValueError("search_query cannot be empty")

        source = self._get_or_create_source()
        self.session.commit()

        run = self.runs.create(source_id=source.id)
        self.session.commit()

        records: list[ArxivRecord] = []
        try:
            with self.client_factory() as client:
                records = client.search(
                    search_query=search_query,
                    max_results=max_results,
                    sort_by=sort_by,
                    sort_order=sort_order,
                )

            counts = {
                "items_created": 0,
                "items_updated": 0,
                "items_skipped": 0,
            }

            with self.session.begin():
                classifier = ArxivCategoryClassifier(self.session)
                for record in records:
                    outcome = self._persist_record(source.id, record, classifier)
                    counts[outcome] += 1

                self.sources.update(
                    source.id,
                    last_success_at=datetime.now(UTC),
                )
                self.runs.finish(
                    run.id,
                    status="completed",
                    items_discovered=len(records),
                    **counts,
                )

            return ArxivIngestionResult(
                run_id=run.id,
                source_id=source.id,
                status="completed",
                items_discovered=len(records),
                **counts,
            )

        except Exception as exc:  # noqa: BLE001
            self.session.rollback()
            error_message = str(exc).strip() or exc.__class__.__name__
            error_message = error_message[:2000]

            with self.session.begin():
                self.runs.finish(
                    run.id,
                    status="failed",
                    items_discovered=len(records),
                    items_created=0,
                    items_updated=0,
                    items_skipped=0,
                    error_message=error_message,
                )

            return ArxivIngestionResult(
                run_id=run.id,
                source_id=source.id,
                status="failed",
                items_discovered=len(records),
                items_created=0,
                items_updated=0,
                items_skipped=0,
                error_message=error_message,
            )

    def _get_or_create_source(self):
        matches = [
            source
            for source in self.sources.list_sources(limit=1000)
            if source.connector_type == self.CONNECTOR_TYPE
        ]

        if len(matches) > 1:
            raise RuntimeError(
                "Multiple arXiv sources exist; resolve the duplicates before ingestion"
            )

        if matches:
            return matches[0]

        return self.sources.create(
            name=self.SOURCE_NAME,
            source_type=self.SOURCE_TYPE,
            connector_type=self.CONNECTOR_TYPE,
            base_url=self.BASE_URL,
            configuration={},
        )

    def _persist_record(
        self,
        source_id: UUID,
        record: ArxivRecord,
        classifier: ArxivCategoryClassifier,
    ) -> str:
        metadata = record.to_metadata()
        document = self.identifiers.get_document_by_identifier(
            identifier_type=self.IDENTIFIER_TYPE,
            identifier_value=record.arxiv_id,
        )

        is_new_document = document is None

        if is_new_document:
            document = self.documents.create(
                title=record.title,
                abstract=record.abstract,
                content_type="research",
                status="active",
                canonical_url=record.abs_url,
                published_at=record.published_at,
                updated_at=record.updated_at,
                raw_metadata=metadata,
            )
            self.identifiers.create(
                document_id=document.id,
                identifier_type=self.IDENTIFIER_TYPE,
                identifier_value=record.arxiv_id,
            )
            changed = False
        else:
            changes = self._document_changes(document, record, metadata)
            if changes:
                self.documents.update(document.id, **changes)
            changed = bool(changes)

        observation = self.observations.get_by_source_external_id(
            source_id=source_id,
            external_id=record.arxiv_id,
        )
        if observation is None:
            self.observations.create(
                document_id=document.id,
                source_id=source_id,
                external_id=record.arxiv_id,
                source_url=record.abs_url,
                source_metadata=metadata,
            )
        else:
            if observation.document_id != document.id:
                raise RuntimeError(
                    "arXiv source observation points to a different canonical document"
                )
            self.observations.refresh_observation(
                observation.id,
                source_url=record.abs_url,
                source_metadata=metadata,
            )

        # Without an explicit version suffix the version is unknown: record
        # no version rather than inventing one.
        new_version = (
            record.version is not None
            and self.versions.get_by_identifier(document.id, record.version) is None
        )
        if new_version:
            self.versions.create(
                document_id=document.id,
                version_identifier=record.version,
                content_hash=None,
                published_at=record.updated_at or record.published_at,
                version_metadata=metadata,
            )

        reclassified = classifier.classify(document.id, record.categories)

        if is_new_document:
            return "items_created"
        if changed or new_version or reclassified:
            return "items_updated"
        return "items_skipped"

    @staticmethod
    def _document_changes(document, record: ArxivRecord, metadata: dict) -> dict:
        changes = {}

        for field, value in (
            ("title", record.title),
            ("abstract", record.abstract),
            ("canonical_url", record.abs_url),
            ("published_at", record.published_at),
            ("updated_at", record.updated_at),
        ):
            current_value = getattr(document, field)

            if isinstance(value, datetime) and isinstance(current_value, datetime):
                current_utc = (
                    current_value.replace(tzinfo=UTC)
                    if current_value.tzinfo is None
                    else current_value.astimezone(UTC)
                )
                incoming_utc = (
                    value.replace(tzinfo=UTC)
                    if value.tzinfo is None
                    else value.astimezone(UTC)
                )
                values_differ = current_utc != incoming_utc
            else:
                values_differ = value is not None and value != current_value

            if value is not None and values_differ:
                changes[field] = value

        existing_metadata = document.raw_metadata or {}
        merged_metadata = {**existing_metadata, **metadata}

        if merged_metadata != existing_metadata:
            changes["raw_metadata"] = merged_metadata

        return changes
