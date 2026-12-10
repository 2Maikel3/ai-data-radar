from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document


class DocumentRelation(Base):
    __tablename__ = "document_relations"

    __table_args__ = (
        UniqueConstraint(
            "source_document_id",
            "target_document_id",
            "relation_type",
            name="uq_document_relations_source_target_type",
        ),
        CheckConstraint(
            "source_document_id != target_document_id",
            name="ck_document_relations_no_self_reference",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    source_document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    target_document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    relation_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    confidence: Mapped[float | None] = mapped_column(Numeric(5, 4))

    evidence_reference: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    source_document: Mapped["Document"] = relationship(
        back_populates="outgoing_relations",
        foreign_keys=[source_document_id],
    )

    target_document: Mapped["Document"] = relationship(
        back_populates="incoming_relations",
        foreign_keys=[target_document_id],
    )
