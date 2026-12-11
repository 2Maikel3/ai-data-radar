"""Application service that persists GitHub releases of watched repositories."""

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
from database.repositories.document_source_repository import (
    DocumentSourceRepository,
)
from database.repositories.ingestion_run_repository import IngestionRunRepository
from database.repositories.source_repository import SourceRepository
from ingestion.connectors.github_releases import (
    GithubRelease,
    GithubReleasesClient,
)
from ingestion.sources.watchlist import WatchedGithubRepo
from intelligence.classification.rule_based import TaxonomyAssigner

CLASSIFICATION_METHOD = "watchlist_mapping"


class ReleasesClient(Protocol):
    def list_releases(
        self, repo: str, *, per_page: int = 10
    ) -> list[GithubRelease]: ...


@dataclass(frozen=True, slots=True)
class GithubIngestionResult:
    run_id: UUID
    source_id: UUID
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


class GithubReleasesIngestionService:
    """Fetch releases for every watched repository, then persist atomically.

    All HTTP calls happen before the persistence transaction. A repository
    that fails to fetch does not block the others: the run ends ``partial``
    with the failures listed in ``error_message``. If every repository
    fails, the run is ``failed`` and nothing is persisted.
    """

    SOURCE_NAME = "GitHub Releases"
    SOURCE_TYPE = "code_repository"
    CONNECTOR_TYPE = "github_releases"
    BASE_URL = "https://github.com"
    IDENTIFIER_TYPE = "github_release"

    def __init__(
        self,
        session: Session,
        client_factory: Callable[
            [], AbstractContextManager[ReleasesClient]
        ] = GithubReleasesClient,
    ) -> None:
        self.session = session
        self.client_factory = client_factory
        self.sources = SourceRepository(session)
        self.runs = IngestionRunRepository(session)
        self.documents = DocumentRepository(session)
        self.identifiers = DocumentIdentifierRepository(session)
        self.observations = DocumentSourceRepository(session)

    def run(
        self,
        repos: Sequence[WatchedGithubRepo],
        *,
        per_repo: int = 10,
    ) -> GithubIngestionResult:
        source = self._get_or_create_source()
        self.session.commit()
        run = self.runs.create(source_id=source.id)
        self.session.commit()

        fetched: list[tuple[WatchedGithubRepo, list[GithubRelease]]] = []
        errors: list[str] = []
        try:
            with self.client_factory() as client:
                for watched in repos:
                    try:
                        releases = client.list_releases(watched.repo, per_page=per_repo)
                    except Exception as exc:  # noqa: BLE001
                        errors.append(f"{watched.repo}: {exc}")
                        continue
                    fetched.append((watched, releases))
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc) or exc.__class__.__name__)

        discovered = sum(len(releases) for _, releases in fetched)
        error_message = "; ".join(errors)[:2000] or None

        if errors and not fetched:
            return self._finish_failed(run.id, source.id, discovered, error_message)

        counts = {"items_created": 0, "items_updated": 0, "items_skipped": 0}
        try:
            with self.session.begin():
                assigner = TaxonomyAssigner(self.session, CLASSIFICATION_METHOD)
                for watched, releases in fetched:
                    for release in releases:
                        outcome = self._persist_release(
                            source.id, watched, release, assigner
                        )
                        counts[outcome] += 1

                status = "partial" if errors else "completed"
                self.sources.update(source.id, last_success_at=datetime.now(UTC))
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
            return self._finish_failed(run.id, source.id, discovered, message)

        return GithubIngestionResult(
            run_id=run.id,
            source_id=source.id,
            status=status,
            items_discovered=discovered,
            error_message=error_message,
            **counts,
        )

    def _finish_failed(
        self,
        run_id: UUID,
        source_id: UUID,
        discovered: int,
        error_message: str | None,
    ) -> GithubIngestionResult:
        with self.session.begin():
            self.runs.finish(
                run_id,
                status="failed",
                items_discovered=discovered,
                items_created=0,
                items_updated=0,
                items_skipped=0,
                error_message=error_message,
            )
        return GithubIngestionResult(
            run_id=run_id,
            source_id=source_id,
            status="failed",
            items_discovered=discovered,
            items_created=0,
            items_updated=0,
            items_skipped=0,
            error_message=error_message,
        )

    def _persist_release(
        self,
        source_id: UUID,
        watched: WatchedGithubRepo,
        release: GithubRelease,
        assigner: TaxonomyAssigner,
    ) -> str:
        metadata = release.to_metadata()
        document = self.identifiers.get_document_by_identifier(
            identifier_type=self.IDENTIFIER_TYPE,
            identifier_value=release.identifier,
        )
        is_new = document is None

        fields = {
            "title": release.title,
            "abstract": release.body,
            "canonical_url": release.html_url,
            "published_at": release.published_at,
        }

        if is_new:
            document = self.documents.create(
                content_type="release",
                status="active",
                raw_metadata=metadata,
                **fields,
            )
            self.identifiers.create(
                document_id=document.id,
                identifier_type=self.IDENTIFIER_TYPE,
                identifier_value=release.identifier,
            )
            changed = False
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
            if document.raw_metadata != metadata:
                changes["raw_metadata"] = metadata
            if changes:
                self.documents.update(document.id, **changes)
            changed = bool(changes)

        observation = self.observations.get_by_source_external_id(
            source_id=source_id,
            external_id=release.identifier,
        )
        if observation is None:
            self.observations.create(
                document_id=document.id,
                source_id=source_id,
                external_id=release.identifier,
                source_url=release.html_url,
                source_metadata=metadata,
            )
        else:
            self.observations.refresh_observation(
                observation.id,
                source_url=release.html_url,
                source_metadata=metadata,
            )

        reclassified = assigner.assign(document.id, watched.categories)

        if is_new:
            return "items_created"
        if changed or reclassified:
            return "items_updated"
        return "items_skipped"

    def _get_or_create_source(self):
        matches = [
            source
            for source in self.sources.list_sources(limit=1000)
            if source.connector_type == self.CONNECTOR_TYPE
        ]
        if len(matches) > 1:
            raise RuntimeError("Multiple GitHub Releases sources exist")
        if matches:
            return matches[0]
        return self.sources.create(
            name=self.SOURCE_NAME,
            source_type=self.SOURCE_TYPE,
            connector_type=self.CONNECTOR_TYPE,
            base_url=self.BASE_URL,
            configuration={},
        )
