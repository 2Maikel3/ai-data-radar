from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.tag import Tag


class TagRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, name: str) -> Tag:
        tag = Tag(name=name)
        self.session.add(tag)
        self.session.flush()
        return tag

    def get_by_id(self, tag_id: UUID) -> Tag | None:
        return self.session.get(Tag, tag_id)

    def get_by_name(self, name: str) -> Tag | None:
        statement = select(Tag).where(Tag.name == name)
        return self.session.scalar(statement)

    def list_tags(self) -> list[Tag]:
        statement = select(Tag).order_by(Tag.name, Tag.id)
        return list(self.session.scalars(statement).all())

    def rename(self, tag_id: UUID, name: str) -> Tag | None:
        tag = self.get_by_id(tag_id)
        if tag is None:
            return None

        tag.name = name
        self.session.flush()
        return tag

    def delete(self, tag_id: UUID) -> bool:
        tag = self.get_by_id(tag_id)
        if tag is None:
            return False

        self.session.delete(tag)
        self.session.flush()
        return True
