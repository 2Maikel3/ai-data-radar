from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.note import Note


class NoteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, document_id: UUID, title: str, content: str) -> Note:
        note = Note(
            document_id=document_id,
            title=title,
            content=content,
        )
        self.session.add(note)
        self.session.flush()
        return note

    def get_by_id(self, note_id: UUID) -> Note | None:
        return self.session.get(Note, note_id)

    def list_by_document(self, document_id: UUID) -> list[Note]:
        statement = (
            select(Note)
            .where(Note.document_id == document_id)
            .order_by(Note.created_at.desc(), Note.id)
        )
        return list(self.session.scalars(statement).all())

    def update(
        self,
        note_id: UUID,
        *,
        title: str | None = None,
        content: str | None = None,
    ) -> Note | None:
        note = self.get_by_id(note_id)
        if note is None:
            return None

        if title is not None:
            note.title = title
        if content is not None:
            note.content = content

        self.session.flush()
        return note

    def delete(self, note_id: UUID) -> bool:
        note = self.get_by_id(note_id)
        if note is None:
            return False

        self.session.delete(note)
        self.session.flush()
        return True
