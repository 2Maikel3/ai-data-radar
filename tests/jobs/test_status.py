from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.main import app
from jobs.ingestion.daily import TaskOutcome
from jobs.status import notify, read_status, write_status

NOW = datetime(2026, 12, 12, 8, tzinfo=UTC)


def test_roundtrip_staleness_and_failures(tmp_path):
    write_status(
        tmp_path,
        [TaskOutcome("a", "completed", "ok"), TaskOutcome("b", "failed", "x")],
        NOW,
    )
    status = read_status(tmp_path)
    assert status.failed == ["b"]
    assert not status.is_stale(NOW + timedelta(hours=10))
    assert status.is_stale(NOW + timedelta(hours=40))


def test_missing_or_corrupt_file_counts_as_stale(tmp_path):
    assert read_status(tmp_path).is_stale()
    (tmp_path / "job_status.json").write_text("{nope")
    assert read_status(tmp_path).is_stale()


def test_status_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    write_status(tmp_path, [TaskOutcome("a", "failed", "boom")])
    body = TestClient(app).get("/api/status").json()
    assert body["failed"] == ["a"] and body["stale"] is False


def test_notify_never_raises(monkeypatch):
    monkeypatch.setattr(
        "subprocess.run", lambda *a, **k: (_ for _ in ()).throw(OSError())
    )
    notify("t", "m")
