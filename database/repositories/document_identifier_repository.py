from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_identifier import DocumentIdentifier


class DocumentIdentifierRepository:
    """Persistence operations for document identifiers."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_id: UUID,
        identifier_type: str,
        identifier_value: str,
    ) -> DocumentIdentifier:
        identifier = DocumentIdentifier(
            document_id=document_id,
            identifier_type=identifier_type,
            identifier_value=identifier_value,
        )

        self.session.add(identifier)
        self.session.flush()

        return identifier

    def get_by_id(
        self,
        identifier_id: UUID,
    ) -> DocumentIdentifier | None:
        return self.session.get(DocumentIdentifier, identifier_id)

    def get_by_identifier(
        self,
        *,
        identifier_type: str,
        identifier_value: str,
    ) -> DocumentIdentifier | None:
        statement = select(DocumentIdentifier).where(
            DocumentIdentifier.identifier_type == identifier_type,
            DocumentIdentifier.identifier_value == identifier_value,
        )

        return self.session.scalar(statement)

    def get_document_by_identifier(
        self,
        *,
        identifier_type: str,
        identifier_value: str,
    ) -> Document | None:
        statement = (
            select(Document)
            .join(
                DocumentIdentifier,
                Document.id == DocumentIdentifier.document_id,
            )
            .where(
                DocumentIdentifier.identifier_type == identifier_type,
                DocumentIdentifier.identifier_value == identifier_value,
            )
        )

        return self.session.scalar(statement)

    def list_by_document(
        self,
        document_id: UUID,
    ) -> list[DocumentIdentifier]:
        statement = (
            select(DocumentIdentifier)
            .where(DocumentIdentifier.document_id == document_id)
            .order_by(
                DocumentIdentifier.identifier_type.asc(),
                DocumentIdentifier.identifier_value.asc(),
            )
        )

        return list(self.session.scalars(statement).all())
