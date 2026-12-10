from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document


class DocumentIdentifier(Base):
    __tablename__ = "document_identifiers"

    __table_args__ = (
        UniqueConstraint(
            "identifier_type",
            "identifier_value",
            name="uq_document_identifiers_type_value",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    identifier_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    identifier_value: Mapped[str] = mapped_column(
        String(512),
        nullable=False,
    )

    document: Mapped["Document"] = relationship(
        back_populates="identifiers",
    )
