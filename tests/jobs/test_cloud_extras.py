from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from database.repositories.document_repository import DocumentRepository
from intelligence.alerts.matcher import parse_alerts
from jobs.sync.cloud_extras import (
    cloud_alert_matches,
    cloud_digests,
    digest_rows,
    metadata,
    sync_extras,
)

ALERTS = parse_alerts(
    {
        "alert": [
            {"name": "RAG", "keywords": ["RAG"]},
            {"name": "Karpathy", "authors": ["karpathy"]},
            {"name": "Nada", "keywords": ["quantum annealing"]},
        ]
    }
)


def dest_engine():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(engine)
    return engine


def write_digests(tmp_path):
    (tmp_path / "2026-12-11.md").write_text("# Day 11", encoding="utf-8")
    (tmp_path / "2026-12-12.md").write_text("# Day 12", encoding="utf-8")
    (tmp_path / "notes.md").write_text("ignored", encoding="utf-8")
    (tmp_path / "weekly").mkdir()
    (tmp_path / "weekly" / "2026-W50.md").write_text("# Week", encoding="utf-8")


def seed(session):
    repo = DocumentRepository(session)
    recent = datetime.now(UTC) - timedelta(days=1)
    rag = repo.create(
        title="Better RAG pipelines",
        content_type="research",
        status="active",
        raw_metadata={"authors": ["Ana"]},
        published_at=recent,
    )
    by_author = repo.create(
        title="Tokenizers",
        content_type="article",
        status="active",
        raw_metadata={"author": "Andrej Karpathy"},
        published_at=recent,
    )
    repo.create(
        title="Old RAG paper",
        content_type="research",
        status="active",
        raw_metadata={},
        published_at=datetime.now(UTC) - timedelta(days=60),
    )
    session.commit()
    return rag, by_author


def test_digest_rows_reads_daily_and_weekly_only(tmp_path):
    write_digests(tmp_path)
    rows = digest_rows(tmp_path)
    assert [(r["name"], r["kind"]) for r in rows] == [
        ("2026-12-11", "daily"),
        ("2026-12-12", "daily"),
        ("2026-W50", "weekly"),
    ]


def test_digest_rows_without_folder(tmp_path):
    assert digest_rows(tmp_path / "missing") == []


def test_sync_extras_writes_digests_and_recent_matches(db_session, tmp_path):
    write_digests(tmp_path)
    rag, by_author = seed(db_session)
    dest = dest_engine()

    counts = sync_extras(db_session, dest, tmp_path, ALERTS)

    assert counts == {"cloud_digests": 3, "cloud_alert_matches": 2}
    with dest.connect() as c:
        matches = {
            (r.alert_name, r.document_id, r.total)
            for r in c.execute(select(cloud_alert_matches))
        }
    assert matches == {("RAG", rag.id, 1), ("Karpathy", by_author.id, 1)}


def test_sync_extras_is_idempotent_and_replaces_matches(db_session, tmp_path):
    write_digests(tmp_path)
    seed(db_session)
    dest = dest_engine()
    sync_extras(db_session, dest, tmp_path, ALERTS)

    (tmp_path / "2026-12-12.md").write_text("# Day 12 v2", encoding="utf-8")
    counts = sync_extras(db_session, dest, tmp_path, ALERTS[:1])

    assert counts == {"cloud_digests": 3, "cloud_alert_matches": 1}
    with dest.connect() as c:
        digests = dict(
            tuple(r)
            for r in c.execute(select(cloud_digests.c.name, cloud_digests.c.markdown))
        )
        names = [r.alert_name for r in c.execute(select(cloud_alert_matches))]
    assert len(digests) == 3
    assert digests["2026-12-12"] == "# Day 12 v2"
    assert names == ["RAG"]


def test_sync_extras_with_no_alerts_clears_matches(db_session, tmp_path):
    seed(db_session)
    dest = dest_engine()
    sync_extras(db_session, dest, tmp_path, ALERTS)
    assert sync_extras(db_session, dest, tmp_path, [])["cloud_alert_matches"] == 0
    with dest.connect() as c:
        assert c.execute(select(cloud_alert_matches)).first() is None
