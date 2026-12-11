from jobs.ingestion.daily import (
    TaskOutcome,
    arxiv_daily_query,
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
