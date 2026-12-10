from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document_version import DocumentVersion


class DocumentContent(Base):
    __tablename__ = "document_contents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    document_version_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    content_format: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    content_text: Mapped[str | None] = mapped_column(Text)

    storage_uri: Mapped[str | None] = mapped_column(
        String(2048),
    )

    content_hash: Mapped[str | None] = mapped_column(
        String(128),
    )

    extraction_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
    )

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    document_version: Mapped["DocumentVersion"] = relationship(
        back_populates="contents",
    )
