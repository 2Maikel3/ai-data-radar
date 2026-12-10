from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.analysis_evidence import AnalysisEvidence


class AnalysisEvidenceRepository:
    """Persistence operations for AI analysis evidence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        analysis_id: UUID,
        claim_path: str,
        source_reference: str,
        evidence_type: str,
        excerpt: str | None = None,
        page_number: int | None = None,
    ) -> AnalysisEvidence:
        evidence = AnalysisEvidence(
            analysis_id=analysis_id,
            claim_path=claim_path,
            source_reference=source_reference,
            evidence_type=evidence_type,
            excerpt=excerpt,
            page_number=page_number,
        )
        self.session.add(evidence)
        self.session.flush()
        return evidence

    def get_by_id(self, evidence_id: UUID) -> AnalysisEvidence | None:
        return self.session.get(AnalysisEvidence, evidence_id)

    def list_by_analysis(
        self,
        analysis_id: UUID,
    ) -> list[AnalysisEvidence]:
        statement = (
            select(AnalysisEvidence)
            .where(AnalysisEvidence.analysis_id == analysis_id)
            .order_by(
                AnalysisEvidence.claim_path.asc(),
                AnalysisEvidence.id.asc(),
            )
        )
        return list(self.session.scalars(statement).all())
