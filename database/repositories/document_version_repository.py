from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_version import DocumentVersion


class DocumentVersionRepository:
    """Persistence operations for document versions."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_id: UUID,
        version_identifier: str,
        content_hash: str | None = None,
        published_at=None,
        version_metadata: dict | None = None,
    ) -> DocumentVersion:
        version = DocumentVersion(
            document_id=document_id,
            version_identifier=version_identifier,
            content_hash=content_hash,
            published_at=published_at,
            version_metadata=version_metadata,
        )

        self.session.add(version)
        self.session.flush()
        return version

    def get_by_id(self, version_id: UUID) -> DocumentVersion | None:
        return self.session.get(DocumentVersion, version_id)

    def get_by_identifier(
        self,
        document_id: UUID,
        version_identifier: str,
    ) -> DocumentVersion | None:
        statement = select(DocumentVersion).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_identifier == version_identifier,
        )
        return self.session.scalar(statement)

    def list_by_document(
        self,
        document_id: UUID,
    ) -> list[DocumentVersion]:
        statement = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(
                DocumentVersion.published_at.asc().nulls_last(),
                DocumentVersion.retrieved_at.asc(),
            )
        )
        return list(self.session.scalars(statement).all())

    def get_latest(self, document_id: UUID) -> DocumentVersion | None:
        statement = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(
                DocumentVersion.published_at.desc().nulls_last(),
                DocumentVersion.retrieved_at.desc(),
                DocumentVersion.id.desc(),
            )
            .limit(1)
        )
        return self.session.scalar(statement)
