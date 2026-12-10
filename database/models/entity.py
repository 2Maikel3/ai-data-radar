from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document_entity import DocumentEntity


class Entity(Base):
    __tablename__ = "entities"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)

    canonical_identifier: Mapped[str | None] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text)

    entity_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    document_relationships: Mapped[list["DocumentEntity"]] = relationship(
        back_populates="entity",
    )
