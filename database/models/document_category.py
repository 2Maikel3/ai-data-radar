from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.category import Category
    from database.models.document import Document


class DocumentCategory(Base):
    __tablename__ = "document_categories"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )

    classification_method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )

    document: Mapped["Document"] = relationship(
        back_populates="category_classifications",
    )

    category: Mapped["Category"] = relationship(
        back_populates="document_classifications",
    )
