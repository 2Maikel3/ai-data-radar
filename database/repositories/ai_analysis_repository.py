from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.ai_analysis import AIAnalysis


class AIAnalysisRepository:
    """Persistence operations for AI analyses."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        document_id: UUID,
        analysis_type: str,
        provider: str,
        model_name: str,
        prompt_version: str,
        schema_version: str,
        structured_output: dict,
        confidence: Decimal | None = None,
    ) -> AIAnalysis:
        analysis = AIAnalysis(
            document_id=document_id,
            analysis_type=analysis_type,
            provider=provider,
            model_name=model_name,
            prompt_version=prompt_version,
            schema_version=schema_version,
            structured_output=structured_output,
            confidence=confidence,
        )
        self.session.add(analysis)
        self.session.flush()
        return analysis

    def get_by_id(self, analysis_id: UUID) -> AIAnalysis | None:
        return self.session.get(AIAnalysis, analysis_id)

    def list_by_document(
        self,
        document_id: UUID,
        *,
        analysis_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AIAnalysis]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")
        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(AIAnalysis).where(AIAnalysis.document_id == document_id)

        if analysis_type is not None:
            statement = statement.where(AIAnalysis.analysis_type == analysis_type)

        statement = (
            statement.order_by(AIAnalysis.created_at.desc(), AIAnalysis.id.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())

    def get_latest_by_type(
        self,
        document_id: UUID,
        analysis_type: str,
    ) -> AIAnalysis | None:
        statement = (
            select(AIAnalysis)
            .where(
                AIAnalysis.document_id == document_id,
                AIAnalysis.analysis_type == analysis_type,
            )
            .order_by(
                AIAnalysis.created_at.desc(),
                AIAnalysis.id.desc(),
            )
            .limit(1)
        )
        return self.session.scalar(statement)
