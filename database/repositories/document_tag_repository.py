from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_tag import DocumentTag


class DocumentTagRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def assign(self, *, document_id: UUID, tag_id: UUID) -> DocumentTag:
        association = DocumentTag(
            document_id=document_id,
            tag_id=tag_id,
        )
        self.session.add(association)
        self.session.flush()
        return association

    def get(self, document_id: UUID, tag_id: UUID) -> DocumentTag | None:
        return self.session.get(DocumentTag, (document_id, tag_id))

    def list_by_document(self, document_id: UUID) -> list[DocumentTag]:
        statement = (
            select(DocumentTag)
            .where(DocumentTag.document_id == document_id)
            .order_by(DocumentTag.tag_id)
        )
        return list(self.session.scalars(statement).all())

    def list_by_tag(self, tag_id: UUID) -> list[DocumentTag]:
        statement = (
            select(DocumentTag)
            .where(DocumentTag.tag_id == tag_id)
            .order_by(DocumentTag.document_id)
        )
        return list(self.session.scalars(statement).all())

    def remove(self, document_id: UUID, tag_id: UUID) -> bool:
        association = self.get(document_id, tag_id)
        if association is None:
            return False

        self.session.delete(association)
        self.session.flush()
        return True
