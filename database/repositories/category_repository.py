from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.category import Category


class CategoryRepository:
    """Persistence operations for categories."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        slug: str,
        name: str,
        parent_id: UUID | None = None,
        description: str | None = None,
    ) -> Category:
        category = Category(
            slug=slug,
            name=name,
            parent_id=parent_id,
            description=description,
        )
        self.session.add(category)
        self.session.flush()
        return category

    def get_by_id(self, category_id: UUID) -> Category | None:
        return self.session.get(Category, category_id)

    def get_by_slug(self, slug: str) -> Category | None:
        statement = select(Category).where(Category.slug == slug)
        return self.session.scalars(statement).one_or_none()

    def list_categories(
        self,
        *,
        parent_id: UUID | None = None,
    ) -> list[Category]:
        statement = select(Category)

        if parent_id is not None:
            statement = statement.where(Category.parent_id == parent_id)

        statement = statement.order_by(Category.name.asc(), Category.id.asc())
        return list(self.session.scalars(statement).all())

    def list_children(self, parent_id: UUID) -> list[Category]:
        statement = (
            select(Category)
            .where(Category.parent_id == parent_id)
            .order_by(Category.name.asc(), Category.id.asc())
        )
        return list(self.session.scalars(statement).all())

    def update(
        self,
        category_id: UUID,
        **changes: object,
    ) -> Category | None:
        allowed_fields = {"name", "parent_id", "description"}
        invalid_fields = set(changes) - allowed_fields

        if invalid_fields:
            raise ValueError(f"Unsupported category fields: {sorted(invalid_fields)}")

        category = self.get_by_id(category_id)
        if category is None:
            return None

        for field, value in changes.items():
            setattr(category, field, value)

        if changes:
            self.session.flush()

        return category
