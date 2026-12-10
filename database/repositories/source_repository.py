from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.source import Source


class SourceRepository:
    """Persistence operations for information sources."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        name: str,
        source_type: str,
        connector_type: str,
        base_url: str | None = None,
        configuration: dict | None = None,
        polling_interval: int | None = None,
        enabled: bool = True,
    ) -> Source:
        source = Source(
            name=name,
            source_type=source_type,
            connector_type=connector_type,
            base_url=base_url,
            configuration=configuration,
            polling_interval=polling_interval,
            enabled=enabled,
        )

        self.session.add(source)
        self.session.flush()

        return source

    def get_by_id(self, source_id: UUID) -> Source | None:
        return self.session.get(Source, source_id)

    def list_sources(
        self,
        *,
        enabled: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Source]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")

        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(Source)

        if enabled is not None:
            statement = statement.where(Source.enabled == enabled)

        statement = (
            statement.order_by(Source.name.asc(), Source.id.asc())
            .offset(offset)
            .limit(limit)
        )

        return list(self.session.scalars(statement).all())

    def update(
        self,
        source_id: UUID,
        **changes: object,
    ) -> Source | None:
        allowed_fields = {
            "name",
            "source_type",
            "connector_type",
            "base_url",
            "configuration",
            "polling_interval",
            "enabled",
            "last_success_at",
            "last_cursor",
        }

        invalid_fields = set(changes) - allowed_fields

        if invalid_fields:
            raise ValueError(f"Unsupported source fields: {sorted(invalid_fields)}")

        source = self.get_by_id(source_id)

        if source is None:
            return None

        for field, value in changes.items():
            setattr(source, field, value)

        if changes:
            self.session.flush()

        return source

    def set_enabled(
        self,
        source_id: UUID,
        enabled: bool,
    ) -> Source | None:
        return self.update(source_id, enabled=enabled)
