from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from backend.app.services import library
from database.base import Base
from database.models.document import Document
from database.models.document_embedding import DocumentEmbedding
from database.models.user_library import UserLibrary
from database.repositories.document_repository import DocumentRepository
from intelligence.embeddings import vectors
from jobs.sync.supabase_sync import cloud_engine, sync


def fresh_engine():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    return engine


def seed(session):
    doc = DocumentRepository(session).create(
        title="Paper",
        content_type="research",
        status="active",
        abstract="x",
        raw_metadata={"authors": ["A"]},
        published_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    session.add(
        DocumentEmbedding(
            document_id=doc.id,
            model_name="m",
            dimensions=2,
            content_hash="h1",
            vector=vectors.pack([0.6, 0.8]),
        )
    )
    session.commit()
    return doc


def counts(engine):
    with Session(engine) as s:
        return {
            "documents": s.scalar(select(func.count()).select_from(Document)),
            "embeddings": s.scalar(select(func.count()).select_from(DocumentEmbedding)),
        }


def test_sync_copies_then_only_changes(db_session):
    doc = seed(db_session)
    dest = fresh_engine()

    first = sync(db_session, dest)
    assert (
        first.inserted["documents"] == 1 and first.inserted["document_embeddings"] == 1
    )
    assert counts(dest) == {"documents": 1, "embeddings": 1}

    again = sync(db_session, dest)
    assert again.inserted["document_embeddings"] == 0  # same hash: not re-sent

    library.set_status(db_session, doc.id, "reading")
    db_session.commit()
    third = sync(db_session, dest)
    assert third.inserted["user_library"] == 1
    with Session(dest) as s:
        assert s.scalar(select(UserLibrary.status)) == "reading"
        doc_copy = s.scalar(select(Document))
        assert doc_copy.raw_metadata == {"authors": ["A"]}


def test_changed_text_resends_the_vector(db_session):
    seed(db_session)
    dest = fresh_engine()
    sync(db_session, dest)
    row = db_session.scalar(select(DocumentEmbedding))
    row.content_hash = "h2"
    row.vector = vectors.pack([1.0, 0.0])
    db_session.commit()

    assert sync(db_session, dest).inserted["document_embeddings"] == 1
    with Session(dest) as s:
        assert vectors.unpack(s.scalar(select(DocumentEmbedding.vector))) == (1.0, 0.0)


def test_cloud_engine_url_normalisation():
    assert (
        cloud_engine("postgres://u:p@h:5432/db").url.drivername == "postgresql+psycopg"
    )
    assert cloud_engine("postgresql://u:p@h/db").url.drivername == "postgresql+psycopg"
