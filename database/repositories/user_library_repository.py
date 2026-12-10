from typing import ClassVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.user_library import UserLibrary


class UserLibraryRepository:
    VALID_STATUSES: ClassVar[frozenset[str]] = {
        "to_review",
        "reading",
        "understood",
        "implemented",
        "discarded",
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, *, document_id: UUID, status: str = "to_review") -> UserLibrary:
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid library status: {status}")

        entry = UserLibrary(document_id=document_id, status=status)
        self.session.add(entry)
        self.session.flush()
        return entry

    def get_by_id(self, entry_id: UUID) -> UserLibrary | None:
        return self.session.get(UserLibrary, entry_id)

    def get_by_document(self, document_id: UUID) -> UserLibrary | None:
        statement = select(UserLibrary).where(UserLibrary.document_id == document_id)
        return self.session.scalar(statement)

    def list_entries(
        self,
        *,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[UserLibrary]:
        if limit <= 0 or offset < 0:
            raise ValueError("Invalid pagination")

        statement = select(UserLibrary)

        if status is not None:
            statement = statement.where(UserLibrary.status == status)

        statement = (
            statement.order_by(UserLibrary.saved_at.desc(), UserLibrary.id)
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(statement).all())

    def update_status(self, document_id: UUID, status: str) -> UserLibrary | None:
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid library status: {status}")

        entry = self.get_by_document(document_id)
        if entry is None:
            return None

        entry.status = status
        self.session.flush()
        return entry

    def remove(self, document_id: UUID) -> bool:
        entry = self.get_by_document(document_id)
        if entry is None:
            return False

        self.session.delete(entry)
        self.session.flush()
        return True
