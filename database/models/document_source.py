from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document
    from database.models.source import Source


class DocumentSource(Base):
    __tablename__ = "document_sources"

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "external_id",
            name="uq_document_sources_source_external",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    external_id: Mapped[str | None] = mapped_column(String(512))

    source_url: Mapped[str | None] = mapped_column(String(2048))

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    source_metadata: Mapped[dict | None] = mapped_column(JSON)

    document: Mapped["Document"] = relationship(
        back_populates="source_observations",
    )

    source: Mapped["Source"] = relationship(
        back_populates="document_observations",
    )
