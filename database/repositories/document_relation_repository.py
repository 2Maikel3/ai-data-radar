from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_relation import DocumentRelation


class DocumentRelationRepository:
    """Persistence operations for document-to-document relationships."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        source_document_id: UUID,
        target_document_id: UUID,
        relation_type: str,
        confidence: float | None = None,
        evidence_reference: str | None = None,
    ) -> DocumentRelation:
        relation = DocumentRelation(
            source_document_id=source_document_id,
            target_document_id=target_document_id,
            relation_type=relation_type,
            confidence=confidence,
            evidence_reference=evidence_reference,
        )
        self.session.add(relation)
        self.session.flush()
        return relation

    def get_by_id(self, relation_id: UUID) -> DocumentRelation | None:
        return self.session.get(DocumentRelation, relation_id)

    def list_outgoing(
        self,
        document_id: UUID,
    ) -> list[DocumentRelation]:
        statement = (
            select(DocumentRelation)
            .where(DocumentRelation.source_document_id == document_id)
            .order_by(
                DocumentRelation.relation_type.asc(),
                DocumentRelation.target_document_id.asc(),
            )
        )
        return list(self.session.scalars(statement).all())

    def list_incoming(
        self,
        document_id: UUID,
    ) -> list[DocumentRelation]:
        statement = (
            select(DocumentRelation)
            .where(DocumentRelation.target_document_id == document_id)
            .order_by(
                DocumentRelation.relation_type.asc(),
                DocumentRelation.source_document_id.asc(),
            )
        )
        return list(self.session.scalars(statement).all())
