from uuid import uuid4

import pytest

from database.repositories.ingestion_run_repository import (
    IngestionRunRepository,
)
from database.repositories.source_repository import SourceRepository


def create_test_source(db_session):
    return SourceRepository(db_session).create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
    )


def test_create_ingestion_run(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    assert run.id is not None
    assert run.source_id == source.id
    assert run.status == "running"
    assert run.started_at is not None
    assert run.finished_at is None
    assert run.items_discovered == 0


def test_get_ingestion_run_by_id(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    created = repository.create(source_id=source.id)
    retrieved = repository.get_by_id(created.id)

    assert retrieved is not None
    assert retrieved.id == created.id


def test_get_nonexistent_ingestion_run(db_session):
    repository = IngestionRunRepository(db_session)

    assert repository.get_by_id(uuid4()) is None


def test_list_runs_by_source_and_status(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    first = repository.create(source_id=source.id)
    second = repository.create(source_id=source.id)

    repository.finish(
        first.id,
        status="completed",
        items_discovered=10,
        items_created=5,
        items_updated=3,
        items_skipped=2,
    )

    running_runs = repository.list_runs(
        source_id=source.id,
        status="running",
    )

    completed_runs = repository.list_runs(
        source_id=source.id,
        status="completed",
    )

    assert len(running_runs) == 1
    assert running_runs[0].id == second.id
    assert len(completed_runs) == 1
    assert completed_runs[0].id == first.id


def test_finish_successful_run(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    finished = repository.finish(
        run.id,
        status="completed",
        items_discovered=100,
        items_created=60,
        items_updated=20,
        items_skipped=20,
    )

    assert finished is not None
    assert finished.status == "completed"
    assert finished.finished_at is not None
    assert finished.items_discovered == 100
    assert finished.items_created == 60
    assert finished.items_updated == 20
    assert finished.items_skipped == 20
    assert finished.error_message is None


def test_finish_failed_run(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    finished = repository.finish(
        run.id,
        status="failed",
        items_discovered=5,
        items_created=2,
        items_updated=0,
        items_skipped=0,
        error_message="Connection timeout",
    )

    assert finished is not None
    assert finished.status == "failed"
    assert finished.error_message == "Connection timeout"
    assert finished.finished_at is not None


def test_finish_rejects_invalid_status(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    with pytest.raises(ValueError):
        repository.finish(
            run.id,
            status="running",
            items_discovered=0,
            items_created=0,
            items_updated=0,
            items_skipped=0,
        )


def test_finish_rejects_negative_counters(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    with pytest.raises(ValueError):
        repository.finish(
            run.id,
            status="completed",
            items_discovered=-1,
            items_created=0,
            items_updated=0,
            items_skipped=0,
        )


def test_finish_rejects_already_finished_run(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)

    repository.finish(
        run.id,
        status="completed",
        items_discovered=1,
        items_created=1,
        items_updated=0,
        items_skipped=0,
    )

    with pytest.raises(ValueError):
        repository.finish(
            run.id,
            status="failed",
            items_discovered=1,
            items_created=0,
            items_updated=0,
            items_skipped=1,
        )


def test_finish_nonexistent_run(db_session):
    repository = IngestionRunRepository(db_session)

    result = repository.finish(
        uuid4(),
        status="completed",
        items_discovered=0,
        items_created=0,
        items_updated=0,
        items_skipped=0,
    )

    assert result is None


def test_finish_rejects_run_not_running(db_session):
    source = create_test_source(db_session)
    repository = IngestionRunRepository(db_session)

    run = repository.create(source_id=source.id)
    run.status = "pending"
    db_session.flush()

    with pytest.raises(ValueError):
        repository.finish(
            run.id,
            status="completed",
            items_discovered=1,
            items_created=1,
            items_updated=0,
            items_skipped=0,
        )
