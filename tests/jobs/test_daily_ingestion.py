from sqlalchemy.exc import OperationalError

from jobs.ingestion import daily
from jobs.ingestion.daily import (
    TaskOutcome,
    arxiv_daily_query,
    cloud_sync_task,
    keep_awake,
    run_tasks,
    single_instance_lock,
)


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None


def test_arxiv_daily_query_joins_categories():
    assert arxiv_daily_query(("cs.AI", "cs.LG")) == "cat:cs.AI OR cat:cs.LG"


def test_run_tasks_continues_after_a_crash():
    def crashing(session):
        raise RuntimeError("boom")

    def working(session):
        return TaskOutcome(name="ok", status="completed", summary="")

    outcomes = run_tasks([("bad", crashing), ("ok", working)], FakeSession)

    assert [(o.name, o.status) for o in outcomes] == [
        ("bad", "failed"),
        ("ok", "completed"),
    ]
    assert outcomes[0].summary == "boom"


def test_single_instance_lock_rejects_second_holder(tmp_path):
    lock_path = tmp_path / "daily.lock"

    with (
        single_instance_lock(lock_path) as first,
        single_instance_lock(lock_path) as second,
    ):
        assert first is True
        assert second is False

    with single_instance_lock(lock_path) as again:
        assert again is True


class RollbackSession:
    rolled_back = 0

    def rollback(self):
        self.rolled_back += 1


class FakeEngine:
    disposed = 0

    def dispose(self):
        self.disposed += 1


def test_cloud_sync_retries_once_after_dropped_connection(monkeypatch):
    from jobs.sync import supabase_sync

    calls = []

    def flaky_sync(session, engine):
        calls.append(engine)
        if len(calls) == 1:
            raise OperationalError("INSERT", {}, Exception("server closed"))
        return supabase_sync.SyncStats({"documents": 3})

    engine = FakeEngine()
    monkeypatch.setattr(daily.settings, "supabase_db_url", "postgresql://x")
    monkeypatch.setattr(supabase_sync, "cloud_engine", lambda url: engine)
    monkeypatch.setattr(supabase_sync, "sync_all", flaky_sync)
    session = RollbackSession()

    outcome = cloud_sync_task()(session)

    assert outcome.status == "completed"
    assert outcome.summary == "rows_sent=3"
    assert len(calls) == 2
    assert session.rolled_back == 1
    assert engine.disposed >= 2


def test_keep_awake_is_a_context_manager():
    with keep_awake():
        pass


def test_ran_today_uses_last_finished_run(tmp_path):
    from datetime import UTC, datetime, timedelta

    from jobs.ingestion.daily import ran_today
    from jobs.status import write_status

    now = datetime.now(UTC)
    assert ran_today(tmp_path, now) is False
    write_status(tmp_path, [], now=now)
    assert ran_today(tmp_path, now) is True
    write_status(tmp_path, [], now=now - timedelta(days=1))
    assert ran_today(tmp_path, now) is False
