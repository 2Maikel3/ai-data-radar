from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models.ai_usage import AIUsage


class AIUsageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        analysis_id: UUID,
        provider: str,
        model_name: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        estimated_cost: Decimal | None = None,
        currency: str = "EUR",
    ) -> AIUsage:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token counts cannot be negative")
        if estimated_cost is not None and estimated_cost < 0:
            raise ValueError("Estimated cost cannot be negative")

        usage = AIUsage(
            analysis_id=analysis_id,
            provider=provider,
            model_name=model_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=estimated_cost,
            currency=currency,
        )
        self.session.add(usage)
        self.session.flush()
        return usage

    def get_by_id(self, usage_id: UUID) -> AIUsage | None:
        return self.session.get(AIUsage, usage_id)

    def list_by_analysis(self, analysis_id: UUID) -> list[AIUsage]:
        statement = (
            select(AIUsage)
            .where(AIUsage.analysis_id == analysis_id)
            .order_by(AIUsage.created_at, AIUsage.id)
        )
        return list(self.session.scalars(statement).all())

    def list_by_provider(
        self, provider: str, *, limit: int = 100, offset: int = 0
    ) -> list[AIUsage]:
        if limit <= 0 or offset < 0:
            raise ValueError("Invalid pagination")

        statement = (
            select(AIUsage)
            .where(AIUsage.provider == provider)
            .order_by(AIUsage.created_at.desc(), AIUsage.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement).all())

    def get_totals(self) -> dict:
        statement = select(
            func.coalesce(func.sum(AIUsage.input_tokens), 0),
            func.coalesce(func.sum(AIUsage.output_tokens), 0),
            func.coalesce(func.sum(AIUsage.estimated_cost), 0),
        )
        input_tokens, output_tokens, estimated_cost = self.session.execute(
            statement
        ).one()

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost": Decimal(str(estimated_cost)),
        }
