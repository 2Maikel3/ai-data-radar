from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from database.models.user_library import UserLibrary
from database.repositories.document_repository import DocumentRepository
from intelligence.entities.tagger import parse_rules, tag_documents
from jobs.sync.public_extras import (
    EXCERPT_CHARS,
    metadata,
    public_digests,
    public_documents,
    public_trends,
    sync_public,
)

NOW = datetime(2026, 12, 13, 8, tzinfo=UTC)


def dest_engine():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(engine)
    return engine


def seed(session):
    repo = DocumentRepository(session)
    doc = repo.create(
        title="DuckDB 2.0 released",
        content_type="release",
        status="active",
        abstract="word " * 200,
        canonical_url="https://x.example/d",
        published_at=NOW - timedelta(days=1),
    )
    repo.create(
        title="Ancient paper",
        content_type="research",
        status="active",
        published_at=NOW - timedelta(days=200),
    )
    repo.create(
        title="Hidden draft",
        content_type="article",
        status="archived",
        published_at=NOW - timedelta(days=1),
    )
    session.add(UserLibrary(document_id=doc.id, status="reading"))
    tag_documents(
        session, parse_rules({"entity": [{"name": "DuckDB", "type": "database"}]})
    )
    session.commit()
    return doc


def test_public_tables_hold_only_recent_active_documents(db_session):
    seed(db_session)
    dest = dest_engine()

    counts = sync_public(db_session, dest, NOW)

    assert counts["public_documents"] == 1
    assert counts["public_digests"] == 1
    with dest.connect() as c:
        row = c.execute(select(public_documents)).one()
    assert row.title == "DuckDB 2.0 released"
    assert row.url == "https://x.example/d"
    assert len(row.excerpt) <= EXCERPT_CHARS and row.excerpt.endswith("…")
    # nothing personal or full-text in the public table
    assert set(public_documents.c.keys()) == {
        "id",
        "title",
        "url",
        "content_type",
        "published_at",
        "discovered_at",
        "moment",
        "excerpt",
        "ai_summary",
        "categories",
    }


def test_trends_cover_the_three_periods(db_session):
    seed(db_session)
    dest = dest_engine()
    sync_public(db_session, dest, NOW)
    with dest.connect() as c:
        rows = c.execute(select(public_trends)).all()
    assert {r.period_days for r in rows} == {7, 14, 30}
    assert all(r.name == "DuckDB" and r.current_count == 1 for r in rows)


def test_public_digest_has_no_personal_section(db_session):
    seed(db_session)
    dest = dest_engine()
    sync_public(db_session, dest, NOW)
    with dest.connect() as c:
        digest = c.execute(select(public_digests)).one()
    assert digest.name == "2026-W50"
    assert "DuckDB 2.0 released" in digest.markdown
    assert "guardado" not in digest.markdown
    assert "tus datos" not in digest.markdown


def test_sync_is_idempotent_and_replaces_documents(db_session):
    seed(db_session)
    dest = dest_engine()
    sync_public(db_session, dest, NOW)
    sync_public(db_session, dest, NOW)
    with dest.connect() as c:
        assert len(c.execute(select(public_documents)).all()) == 1
        assert len(c.execute(select(public_digests)).all()) == 1
