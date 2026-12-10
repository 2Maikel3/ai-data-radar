from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database.base import Base

if TYPE_CHECKING:
    from database.models.ai_analysis import AIAnalysis


class AnalysisEvidence(Base):
    __tablename__ = "analysis_evidence"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)

    analysis_id: Mapped[UUID] = mapped_column(
        ForeignKey("ai_analyses.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    claim_path: Mapped[str] = mapped_column(String(512), nullable=False)

    source_reference: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    excerpt: Mapped[str | None] = mapped_column(Text)

    page_number: Mapped[int | None] = mapped_column(Integer)

    evidence_type: Mapped[str] = mapped_column(String(100), nullable=False)

    analysis: Mapped["AIAnalysis"] = relationship(
        back_populates="evidence_records",
    )
