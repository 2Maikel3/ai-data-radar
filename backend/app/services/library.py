"""Personal library: save documents with a reading status, and keep notes.

Notes and statuses are the user's own data. They are never touched by
ingestion or by AI, and stay apart from the AI summaries.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.note import Note
from database.repositories.note_repository import NoteRepository
from database.repositories.user_library_repository import UserLibraryRepository

STATUSES = tuple(sorted(UserLibraryRepository.VALID_STATUSES))
TITLE_CHARS = 60


class LibraryError(Exception):
    status_code = 400


class DocumentMissing(LibraryError):
    status_code = 404


class NoteMissing(LibraryError):
    status_code = 404


def _require_document(session: Session, document_id: UUID) -> None:
    if session.get(Document, document_id) is None:
        raise DocumentMissing("Document not found")


def set_status(session: Session, document_id: UUID, status: str) -> None:
    """Save the document (or change its status). Caller validates ``status``."""
    _require_document(session, document_id)
    repo = UserLibraryRepository(session)
    if repo.get_by_document(document_id) is None:
        repo.add(document_id=document_id, status=status)
    else:
        repo.update_status(document_id, status)
    session.commit()


def remove(session: Session, document_id: UUID) -> None:
    _require_document(session, document_id)
    UserLibraryRepository(session).remove(document_id)
    session.commit()


def add_note(session: Session, document_id: UUID, content: str) -> Note:
    _require_document(session, document_id)
    text = content.strip()
    title = " ".join(text.split())[:TITLE_CHARS]
    note = NoteRepository(session).create(
        document_id=document_id, title=title, content=text
    )
    session.commit()
    return note


def delete_note(session: Session, note_id: UUID) -> None:
    if not NoteRepository(session).delete(note_id):
        raise NoteMissing("Note not found")
    session.commit()
