from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.ai_analysis import AIAnalysis
    from database.models.document_category import DocumentCategory
    from database.models.document_entity import DocumentEntity
    from database.models.document_identifier import DocumentIdentifier
    from database.models.document_relation import DocumentRelation
    from database.models.document_source import DocumentSource
    from database.models.document_tag import DocumentTag
    from database.models.document_version import DocumentVersion
    from database.models.note import Note
    from database.models.user_library import UserLibrary


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    abstract: Mapped[str | None] = mapped_column(Text)

    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    canonical_url: Mapped[str | None] = mapped_column(String(2048))

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    language: Mapped[str | None] = mapped_column(String(20))
    raw_metadata: Mapped[dict | None] = mapped_column(JSON)
    content_hash: Mapped[str | None] = mapped_column(String(128))

    status: Mapped[str] = mapped_column(String(50), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    source_observations: Mapped[list["DocumentSource"]] = relationship(
        back_populates="document",
        passive_deletes="all",
    )

    identifiers: Mapped[list["DocumentIdentifier"]] = relationship(
        back_populates="document",
        passive_deletes="all",
    )

    category_classifications: Mapped[list["DocumentCategory"]] = relationship(
        back_populates="document",
    )

    entity_relationships: Mapped[list["DocumentEntity"]] = relationship(
        back_populates="document",
    )

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
    )

    ai_analyses: Mapped[list["AIAnalysis"]] = relationship(
        back_populates="document",
    )

    outgoing_relations: Mapped[list["DocumentRelation"]] = relationship(
        back_populates="source_document",
        foreign_keys="DocumentRelation.source_document_id",
        passive_deletes="all",
    )

    incoming_relations: Mapped[list["DocumentRelation"]] = relationship(
        back_populates="target_document",
        foreign_keys="DocumentRelation.target_document_id",
        passive_deletes="all",
    )

    library_entry: Mapped["UserLibrary | None"] = relationship(
        back_populates="document",
        passive_deletes="all",
    )

    notes: Mapped[list["Note"]] = relationship(
        back_populates="document",
        passive_deletes="all",
    )

    tag_associations: Mapped[list["DocumentTag"]] = relationship(
        back_populates="document",
        passive_deletes="all",
    )
