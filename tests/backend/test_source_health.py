from datetime import UTC, datetime, timedelta

from backend.app.services.source_health import feed_health
from database.models.document_source import DocumentSource
from database.models.ingestion_run import IngestionRun
from database.models.source import Source
from database.repositories.document_repository import DocumentRepository

NOW = datetime(2026, 12, 13, tzinfo=UTC)


def make_source(session):
    source = Source(
        name="Blogs",
        source_type="feed",
        connector_type="feeds",
        enabled=True,
    )
    session.add(source)
    session.flush()
    return source


def add_item(session, source, feed, days_ago):
    doc = DocumentRepository(session).create(
        title=f"{feed} post",
        content_type="article",
        status="active",
        published_at=NOW - timedelta(days=days_ago),
    )
    session.add(
        DocumentSource(
            document_id=doc.id,
            source_id=source.id,
            external_id=f"{feed}{days_ago}",
            first_seen_at=NOW,
            last_seen_at=NOW,
            source_metadata={"feed": feed},
        )
    )


def test_feed_states(db_session):
    source = make_source(db_session)
    add_item(db_session, source, "Fresh", 2)
    add_item(db_session, source, "Old", 200)
    for _ in range(3):
        db_session.add(
            IngestionRun(
                source_id=source.id,
                started_at=NOW,
                status="partial",
                items_discovered=0,
                items_created=0,
                items_updated=0,
                items_skipped=0,
                error_message="Broken: timeout",
            )
        )
    db_session.commit()

    health = {
        h.name: h.status
        for h in feed_health(db_session, ["Fresh", "Old", "Broken", "Never"], now=NOW)
    }

    assert health == {
        "Fresh": "ok",
        "Old": "silent",
        "Broken": "failing",
        "Never": "empty",
    }
