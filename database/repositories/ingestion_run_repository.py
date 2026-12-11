from datetime import UTC, datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from database.models.ingestion_run import IngestionRun


class IngestionRunRepository:
    """Persistence operations for ingestion runs."""

    TERMINAL_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"completed", "partial", "failed"}
    )

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, source_id: UUID) -> IngestionRun:
        run = IngestionRun(
            source_id=source_id,
            status="running",
        )

        self.session.add(run)
        self.session.flush()

        return run

    def get_by_id(self, run_id: UUID) -> IngestionRun | None:
        return self.session.get(IngestionRun, run_id)

    def list_runs(
        self,
        *,
        source_id: UUID | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[IngestionRun]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(IngestionRun)

        if source_id is not None:
            statement = statement.where(IngestionRun.source_id == source_id)

        if status is not None:
            statement = statement.where(IngestionRun.status == status)

        statement = (
            statement.order_by(
                IngestionRun.started_at.desc(),
                IngestionRun.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        return list(self.session.scalars(statement).all())

    def finish(
        self,
        run_id: UUID,
        *,
        status: str,
        items_discovered: int,
        items_created: int,
        items_updated: int,
        items_skipped: int,
        error_message: str | None = None,
    ) -> IngestionRun | None:
        if status not in self.TERMINAL_STATUSES:
            raise ValueError(f"Invalid terminal status: {status}")

        counters = {
            "items_discovered": items_discovered,
            "items_created": items_created,
            "items_updated": items_updated,
            "items_skipped": items_skipped,
        }

        for name, value in counters.items():
            if value < 0:
                raise ValueError(f"{name} cannot be negative")

        statement = (
            update(IngestionRun)
            .where(
                IngestionRun.id == run_id,
                IngestionRun.status == "running",
                IngestionRun.finished_at.is_(None),
            )
            .values(
                status=status,
                finished_at=datetime.now(UTC),
                items_discovered=items_discovered,
                items_created=items_created,
                items_updated=items_updated,
                items_skipped=items_skipped,
                error_message=error_message,
            )
            .execution_options(synchronize_session="fetch")
        )

        result = self.session.execute(
            statement.execution_options(synchronize_session=False)
        )

        if result.rowcount != 1:
            run = self.get_by_id(run_id)

            if run is None:
                return None

            raise ValueError("Ingestion run is not running or has already finished")

        run = self.get_by_id(run_id)

        if run is not None:
            self.session.refresh(run)

        return run
