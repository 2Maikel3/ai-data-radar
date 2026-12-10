from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document
    from database.models.tag import Tag


class DocumentTag(Base):
    __tablename__ = "document_tags"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        primary_key=True,
    )

    tag_id: Mapped[UUID] = mapped_column(
        ForeignKey("tags.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )

    document: Mapped["Document"] = relationship(
        back_populates="tag_associations",
    )

    tag: Mapped["Tag"] = relationship(
        back_populates="document_associations",
    )
