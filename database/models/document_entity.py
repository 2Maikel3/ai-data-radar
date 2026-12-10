from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document
    from database.models.entity import Entity


class DocumentEntity(Base):
    __tablename__ = "document_entities"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    entity_id: Mapped[UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )

    relationship_type: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    evidence_reference: Mapped[str | None] = mapped_column(String(2048))

    document: Mapped["Document"] = relationship(
        back_populates="entity_relationships",
    )

    entity: Mapped["Entity"] = relationship(
        back_populates="document_relationships",
    )
