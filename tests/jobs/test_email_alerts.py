from datetime import UTC, datetime

from backend.app.core.config import settings
from database.repositories.document_repository import DocumentRepository
from jobs.notify import email_alerts


def configure(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "alert_email_to", "me@example.com")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_user", "bot@example.com")
    monkeypatch.setattr(settings, "smtp_password", "secret")
    alerts = tmp_path / "alerts.toml"
    alerts.write_text('[[alert]]\nname = "DuckDB"\nkeywords = ["duckdb"]\n')
    monkeypatch.setattr(
        email_alerts,
        "load_alerts",
        lambda: __import__("intelligence.alerts.matcher", fromlist=["x"]).load_alerts(
            alerts
        ),
    )


def test_not_configured_sends_nothing(db_session, monkeypatch):
    monkeypatch.setattr(settings, "smtp_password", None)
    assert email_alerts.run(db_session).startswith("skipped")


def test_sends_new_matches_once(db_session, monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    DocumentRepository(db_session).create(
        title="DuckDB 2.0 released",
        content_type="article",
        status="active",
        published_at=datetime.now(UTC),
    )
    db_session.commit()
    sent = []
    monkeypatch.setattr(email_alerts, "send", sent.append)

    assert email_alerts.run(db_session) == "emailed 1 matches"
    assert "DuckDB 2.0 released" in sent[0].get_content()
    assert sent[0]["To"] == "me@example.com"
    assert email_alerts.run(db_session) == "nothing new"
    assert len(sent) == 1
