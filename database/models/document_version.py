from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document import Document
    from database.models.document_content import DocumentContent


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_identifier",
            name="uq_document_versions_document_version",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    version_identifier: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    content_hash: Mapped[str | None] = mapped_column(String(128))

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    version_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)

    document: Mapped["Document"] = relationship(
        back_populates="versions",
    )

    contents: Mapped[list["DocumentContent"]] = relationship(
        back_populates="document_version",
        passive_deletes="all",
    )
