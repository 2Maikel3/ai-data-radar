from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.entity import Entity


class EntityRepository:
    """Persistence operations for knowledge entities."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        name: str,
        entity_type: str,
        canonical_identifier: str | None = None,
        description: str | None = None,
        entity_metadata: dict | None = None,
    ) -> Entity:
        entity = Entity(
            name=name,
            entity_type=entity_type,
            canonical_identifier=canonical_identifier,
            description=description,
            entity_metadata=entity_metadata,
        )
        self.session.add(entity)
        self.session.flush()
        return entity

    def get_by_id(self, entity_id: UUID) -> Entity | None:
        return self.session.get(Entity, entity_id)

    def list_entities(
        self,
        *,
        entity_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Entity]:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")
        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(Entity)

        if entity_type is not None:
            statement = statement.where(Entity.entity_type == entity_type)

        statement = (
            statement.order_by(Entity.name.asc(), Entity.id.asc())
            .offset(offset)
            .limit(limit)
        )
        return list(self.session.scalars(statement).all())

    def list_by_canonical_identifier(
        self,
        canonical_identifier: str,
    ) -> list[Entity]:
        statement = (
            select(Entity)
            .where(Entity.canonical_identifier == canonical_identifier)
            .order_by(Entity.name.asc(), Entity.id.asc())
        )
        return list(self.session.scalars(statement).all())

    def update(
        self,
        entity_id: UUID,
        **changes: object,
    ) -> Entity | None:
        allowed_fields = {
            "name",
            "entity_type",
            "canonical_identifier",
            "description",
            "entity_metadata",
        }
        invalid_fields = set(changes) - allowed_fields

        if invalid_fields:
            raise ValueError(f"Unsupported entity fields: {sorted(invalid_fields)}")

        entity = self.get_by_id(entity_id)
        if entity is None:
            return None

        for field, value in changes.items():
            setattr(entity, field, value)

        if changes:
            self.session.flush()

        return entity
