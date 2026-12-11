"""Application service that persists trending Hugging Face models."""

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
from database.repositories.ingestion_run_repository import IngestionRunRepository
from database.repositories.source_repository import SourceRepository
from ingestion.connectors.huggingface import HuggingFaceClient, HuggingFaceModel
from intelligence.classification.huggingface_mapping import map_pipeline_tag
from intelligence.classification.rule_based import TaxonomyAssigner

CLASSIFICATION_METHOD = "huggingface_pipeline_mapping"


class ModelsClient(Protocol):
    def trending_models(self, *, limit: int = 30) -> list[HuggingFaceModel]: ...


@dataclass(frozen=True, slots=True)
class HuggingFaceIngestionResult:
    run_id: UUID
    source_id: UUID
    status: str
    items_discovered: int
    items_created: int
    items_updated: int
    items_skipped: int
    error_message: str | None = None


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class HuggingFaceIngestionService:
    """Fetch the trending models list, then persist it atomically.

    Popularity counters go to the source observation (refreshed each run);
    the canonical document only changes when stable metadata changes.
    """

    SOURCE_NAME = "Hugging Face Hub"
    SOURCE_TYPE = "model_hub"
    CONNECTOR_TYPE = "huggingface"
    BASE_URL = "https://huggingface.co"
    IDENTIFIER_TYPE = "huggingface_model"

    def __init__(
        self,
        session: Session,
        client_factory: Callable[
            [], AbstractContextManager[ModelsClient]
        ] = HuggingFaceClient,
    ) -> None:
        self.session = session
        self.client_factory = client_factory
        self.sources = SourceRepository(session)
        self.runs = IngestionRunRepository(session)
        self.documents = DocumentRepository(session)
        self.identifiers = DocumentIdentifierRepository(session)
        self.observations = DocumentSourceRepository(session)

    def run(self, *, limit: int = 30) -> HuggingFaceIngestionResult:
        source = self._get_or_create_source()
        self.session.commit()
        run = self.runs.create(source_id=source.id)
        self.session.commit()

        models: list[HuggingFaceModel] = []
        try:
            with self.client_factory() as client:
                models = client.trending_models(limit=limit)

            counts = {"items_created": 0, "items_updated": 0, "items_skipped": 0}
            with self.session.begin():
                assigner = TaxonomyAssigner(self.session, CLASSIFICATION_METHOD)
                for model in models:
                    counts[self._persist_model(source.id, model, assigner)] += 1
                self.sources.update(source.id, last_success_at=datetime.now(UTC))
                self.runs.finish(
                    run.id,
                    status="completed",
                    items_discovered=len(models),
                    **counts,
                )
            return HuggingFaceIngestionResult(
                run_id=run.id,
                source_id=source.id,
                status="completed",
                items_discovered=len(models),
                **counts,
            )
        except Exception as exc:  # noqa: BLE001
            self.session.rollback()
            message = (str(exc).strip() or exc.__class__.__name__)[:2000]
            with self.session.begin():
                self.runs.finish(
                    run.id,
                    status="failed",
                    items_discovered=len(models),
                    items_created=0,
                    items_updated=0,
                    items_skipped=0,
                    error_message=message,
                )
            return HuggingFaceIngestionResult(
                run_id=run.id,
                source_id=source.id,
                status="failed",
                items_discovered=len(models),
                items_created=0,
                items_updated=0,
                items_skipped=0,
                error_message=message,
            )

    def _persist_model(
        self,
        source_id: UUID,
        model: HuggingFaceModel,
        assigner: TaxonomyAssigner,
    ) -> str:
        metadata = model.stable_metadata()
        document = self.identifiers.get_document_by_identifier(
            identifier_type=self.IDENTIFIER_TYPE,
            identifier_value=model.model_id,
        )
        is_new = document is None

        if is_new:
            document = self.documents.create(
                title=model.model_id,
                content_type="model",
                status="active",
                canonical_url=model.url,
                published_at=model.created_at,
                updated_at=model.last_modified,
                raw_metadata=metadata,
            )
            self.identifiers.create(
                document_id=document.id,
                identifier_type=self.IDENTIFIER_TYPE,
                identifier_value=model.model_id,
            )
            changed = False
        else:
            changes: dict[str, object] = {}
            if document.raw_metadata != metadata:
                changes["raw_metadata"] = metadata
            if model.last_modified is not None and _as_utc(
                document.updated_at
            ) != _as_utc(model.last_modified):
                changes["updated_at"] = model.last_modified
            if changes:
                self.documents.update(document.id, **changes)
            changed = bool(changes)

        observation = self.observations.get_by_source_external_id(
            source_id=source_id,
            external_id=model.model_id,
        )
        if observation is None:
            self.observations.create(
                document_id=document.id,
                source_id=source_id,
                external_id=model.model_id,
                source_url=model.url,
                source_metadata=model.observation_metadata(),
            )
        else:
            self.observations.refresh_observation(
                observation.id,
                source_url=model.url,
                source_metadata=model.observation_metadata(),
            )

        reclassified = assigner.assign(
            document.id, map_pipeline_tag(model.pipeline_tag)
        )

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
            raise RuntimeError("Multiple Hugging Face sources exist")
        if matches:
            return matches[0]
        return self.sources.create(
            name=self.SOURCE_NAME,
            source_type=self.SOURCE_TYPE,
            connector_type=self.CONNECTOR_TYPE,
            base_url=self.BASE_URL,
            configuration={},
        )
