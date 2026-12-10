from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document


class DocumentRepository:
    """Persistence operations for documents."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        title: str,
        content_type: str,
        status: str,
        abstract: str | None = None,
        canonical_url: str | None = None,
        published_at: datetime | None = None,
        updated_at: datetime | None = None,
        language: str | None = None,
        raw_metadata: dict | None = None,
        content_hash: str | None = None,
    ) -> Document:
        document = Document(
            title=title,
            content_type=content_type,
            status=status,
            abstract=abstract,
            canonical_url=canonical_url,
            published_at=published_at,
            updated_at=updated_at,
            language=language,
            raw_metadata=raw_metadata,
            content_hash=content_hash,
        )

        self.session.add(document)
        self.session.flush()

        return document

    def get_by_id(self, document_id: UUID) -> Document | None:
        return self.session.get(Document, document_id)

    def list_documents(
        self,
        *,
        content_type: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Document]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(Document)

        if content_type is not None:
            statement = statement.where(Document.content_type == content_type)

        if status is not None:
            statement = statement.where(Document.status == status)

        statement = (
            statement.order_by(
                Document.discovered_at.desc(),
                Document.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.session.scalars(statement).all())

    def list_by_canonical_url(
        self,
        canonical_url: str,
    ) -> list[Document]:
        statement = (
            select(Document)
            .where(Document.canonical_url == canonical_url)
            .order_by(Document.discovered_at.desc())
        )

        return list(self.session.scalars(statement).all())

    def update(
        self,
        document_id: UUID,
        **changes: object,
    ) -> Document | None:
        allowed_fields = {
            "title",
            "abstract",
            "content_type",
            "canonical_url",
            "published_at",
            "updated_at",
            "language",
            "raw_metadata",
            "content_hash",
            "status",
        }

        invalid_fields = set(changes) - allowed_fields

        if invalid_fields:
            raise ValueError(f"Unsupported document fields: {sorted(invalid_fields)}")

        document = self.get_by_id(document_id)

        if document is None:
            return None

        for field, value in changes.items():
            setattr(document, field, value)

        if changes:
            self.session.flush()

        return document
