from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.document_source import DocumentSource
    from database.models.ingestion_run import IngestionRun


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    name: Mapped[str] = mapped_column(String(255), nullable=False)

    source_type: Mapped[str] = mapped_column(String(50), nullable=False)

    base_url: Mapped[str | None] = mapped_column(String(2048))

    connector_type: Mapped[str] = mapped_column(String(100), nullable=False)

    configuration: Mapped[dict | None] = mapped_column(JSON)

    polling_interval: Mapped[int | None] = mapped_column(Integer)

    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    last_cursor: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    ingestion_runs: Mapped[list["IngestionRun"]] = relationship(
        back_populates="source",
        passive_deletes="all",
    )

    document_observations: Mapped[list["DocumentSource"]] = relationship(
        back_populates="source",
        passive_deletes="all",
    )
