from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_content import DocumentContent


class DocumentContentRepository:
    """Persistence operations for extracted document content."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_version_id: UUID,
        content_format: str,
        content_text: str | None = None,
        storage_uri: str | None = None,
        content_hash: str | None = None,
        extraction_status: str = "pending",
    ) -> DocumentContent:
        content = DocumentContent(
            document_version_id=document_version_id,
            content_format=content_format,
            content_text=content_text,
            storage_uri=storage_uri,
            content_hash=content_hash,
            extraction_status=extraction_status,
        )
        self.session.add(content)
        self.session.flush()
        return content

    def get_by_id(self, content_id: UUID) -> DocumentContent | None:
        return self.session.get(DocumentContent, content_id)

    def list_by_version(
        self,
        document_version_id: UUID,
    ) -> list[DocumentContent]:
        statement = (
            select(DocumentContent)
            .where(DocumentContent.document_version_id == document_version_id)
            .order_by(
                DocumentContent.retrieved_at.desc(),
                DocumentContent.id.desc(),
            )
        )
        return list(self.session.scalars(statement).all())

    def update(
        self,
        content_id: UUID,
        **changes: object,
    ) -> DocumentContent | None:
        allowed_fields = {
            "content_format",
            "content_text",
            "storage_uri",
            "content_hash",
            "extraction_status",
        }

        invalid_fields = set(changes) - allowed_fields
        if invalid_fields:
            raise ValueError(f"Unsupported content fields: {sorted(invalid_fields)}")

        content = self.get_by_id(content_id)
        if content is None:
            return None

        for field, value in changes.items():
            setattr(content, field, value)

        if changes:
            self.session.flush()

        return content


def get_full_text(session: Session, document_id: UUID) -> str | None:
    """The most recent successfully extracted text of a document, if any."""
    from database.models.document_version import DocumentVersion

    return session.scalar(
        select(DocumentContent.content_text)
        .join(
            DocumentVersion, DocumentVersion.id == DocumentContent.document_version_id
        )
        .where(
            DocumentVersion.document_id == document_id,
            DocumentContent.extraction_status == "extracted",
        )
        .order_by(DocumentContent.retrieved_at.desc())
        .limit(1)
    )
