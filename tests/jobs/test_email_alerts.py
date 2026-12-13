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
    monkeypatch.setattr(settings, "resend_api_key", None)
    monkeypatch.setattr(settings, "alert_email_to", None)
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


def test_resend_is_used_when_key_is_set(db_session, monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    monkeypatch.setattr(settings, "smtp_password", None)
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    DocumentRepository(db_session).create(
        title="DuckDB tips",
        content_type="article",
        status="active",
        published_at=datetime.now(UTC),
    )
    db_session.commit()
    calls = []

    class Reply:
        status_code = 200

    monkeypatch.setattr(
        email_alerts.httpx, "post", lambda url, **kw: calls.append((url, kw)) or Reply()
    )
    assert email_alerts.run(db_session) == "emailed 1 matches"
    url, kw = calls[0]
    assert url == "https://api.resend.com/emails"
    assert kw["json"]["to"] == ["me@example.com"]
    assert kw["json"]["from"].endswith("<onboarding@resend.dev>")


def test_weekly_digest_email_has_the_text(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    sent = []
    monkeypatch.setattr(email_alerts, "send", sent.append)
    email_alerts.send_weekly("# Semana 50\nTodo bien")
    assert sent[0]["Subject"].endswith("resumen semanal")
    assert "Todo bien" in sent[0].get_content()
