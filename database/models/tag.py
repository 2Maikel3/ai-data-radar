from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document_tag import DocumentTag


class Tag(Base):
    __tablename__ = "tags"

    __table_args__ = (
        UniqueConstraint(
            "name",
            name="uq_tags_name",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    document_associations: Mapped[list["DocumentTag"]] = relationship(
        back_populates="tag",
        passive_deletes="all",
    )
