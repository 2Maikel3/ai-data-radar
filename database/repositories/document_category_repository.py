from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document_category import DocumentCategory


class DocumentCategoryRepository:
    """Persistence operations for document classifications."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def assign(
        self,
        *,
        document_id: UUID,
        category_id: UUID,
        classification_method: str,
        confidence: Decimal | None = None,
    ) -> DocumentCategory:
        classification = DocumentCategory(
            document_id=document_id,
            category_id=category_id,
            classification_method=classification_method,
            confidence=confidence,
        )
        self.session.add(classification)
        self.session.flush()
        return classification

    def get(
        self,
        document_id: UUID,
        category_id: UUID,
    ) -> DocumentCategory | None:
        return self.session.get(
            DocumentCategory,
            (document_id, category_id),
        )

    def list_by_document(
        self,
        document_id: UUID,
    ) -> list[DocumentCategory]:
        statement = (
            select(DocumentCategory)
            .where(DocumentCategory.document_id == document_id)
            .order_by(DocumentCategory.category_id.asc())
        )
        return list(self.session.scalars(statement).all())

    def remove(self, document_id: UUID, category_id: UUID) -> bool:
        classification = self.get(document_id, category_id)
        if classification is None:
            return False

        self.session.delete(classification)
        self.session.flush()
        return True

    def list_by_category(
        self,
        category_id: UUID,
    ) -> list[DocumentCategory]:
        statement = (
            select(DocumentCategory)
            .where(DocumentCategory.category_id == category_id)
            .order_by(DocumentCategory.document_id.asc())
        )
        return list(self.session.scalars(statement).all())

    def update(
        self,
        document_id: UUID,
        category_id: UUID,
        *,
        classification_method: str | None = None,
        confidence: Decimal | None = None,
    ) -> DocumentCategory | None:
        classification = self.get(document_id, category_id)
        if classification is None:
            return None

        if classification_method is not None:
            classification.classification_method = classification_method

        if confidence is not None:
            classification.confidence = confidence

        self.session.flush()
        return classification
