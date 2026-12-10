from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_entity import DocumentEntity


class DocumentEntityRepository:
    """Persistence operations for document-entity relationships."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_id: UUID,
        entity_id: UUID,
        relationship_type: str,
        evidence_reference: str | None = None,
    ) -> DocumentEntity:
        relationship = DocumentEntity(
            document_id=document_id,
            entity_id=entity_id,
            relationship_type=relationship_type,
            evidence_reference=evidence_reference,
        )
        self.session.add(relationship)
        self.session.flush()
        return relationship

    def get(
        self,
        document_id: UUID,
        entity_id: UUID,
        relationship_type: str,
    ) -> DocumentEntity | None:
        return self.session.get(
            DocumentEntity,
            (document_id, entity_id, relationship_type),
        )

    def list_by_document(
        self,
        document_id: UUID,
    ) -> list[DocumentEntity]:
        statement = (
            select(DocumentEntity)
            .where(DocumentEntity.document_id == document_id)
            .order_by(
                DocumentEntity.entity_id.asc(),
                DocumentEntity.relationship_type.asc(),
            )
        )
        return list(self.session.scalars(statement).all())

    def list_by_entity(
        self,
        entity_id: UUID,
    ) -> list[DocumentEntity]:
        statement = (
            select(DocumentEntity)
            .where(DocumentEntity.entity_id == entity_id)
            .order_by(
                DocumentEntity.document_id.asc(),
                DocumentEntity.relationship_type.asc(),
            )
        )
        return list(self.session.scalars(statement).all())
