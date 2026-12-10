from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_source import DocumentSource


class DocumentSourceRepository:
    """Persistence operations for document source observations."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_id: UUID,
        source_id: UUID,
        external_id: str | None = None,
        source_url: str | None = None,
        source_metadata: dict | None = None,
    ) -> DocumentSource:
        observation = DocumentSource(
            document_id=document_id,
            source_id=source_id,
            external_id=external_id,
            source_url=source_url,
            source_metadata=source_metadata,
        )

        self.session.add(observation)
        self.session.flush()

        return observation

    def get_by_id(
        self,
        observation_id: UUID,
    ) -> DocumentSource | None:
        return self.session.get(DocumentSource, observation_id)

    def get_by_source_external_id(
        self,
        *,
        source_id: UUID,
        external_id: str,
    ) -> DocumentSource | None:
        statement = select(DocumentSource).where(
            DocumentSource.source_id == source_id,
            DocumentSource.external_id == external_id,
        )

        return self.session.scalar(statement)

    def list_by_document(
        self,
        document_id: UUID,
    ) -> list[DocumentSource]:
        statement = (
            select(DocumentSource)
            .where(DocumentSource.document_id == document_id)
            .order_by(
                DocumentSource.first_seen_at.asc(),
                DocumentSource.id.asc(),
            )
        )

        return list(self.session.scalars(statement).all())

    def list_by_source(
        self,
        source_id: UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DocumentSource]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = (
            select(DocumentSource)
            .where(DocumentSource.source_id == source_id)
            .order_by(
                DocumentSource.last_seen_at.desc(),
                DocumentSource.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.session.scalars(statement).all())

    def refresh_observation(
        self,
        observation_id: UUID,
        *,
        source_url: str | None = None,
        source_metadata: dict | None = None,
    ) -> DocumentSource | None:
        observation = self.get_by_id(observation_id)

        if observation is None:
            return None

        observation.last_seen_at = datetime.now(UTC)
        observation.source_url = source_url
        observation.source_metadata = source_metadata

        self.session.flush()

        return observation
