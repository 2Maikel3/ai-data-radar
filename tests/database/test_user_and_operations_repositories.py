from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from database.models.ai_analysis import AIAnalysis
from database.repositories.ai_usage_repository import AIUsageRepository
from database.repositories.document_repository import DocumentRepository
from database.repositories.document_tag_repository import DocumentTagRepository
from database.repositories.job_repository import JobRepository
from database.repositories.note_repository import NoteRepository
from database.repositories.tag_repository import TagRepository
from database.repositories.user_library_repository import UserLibraryRepository


def create_document(session):
    return DocumentRepository(session).create(
        title="Test document",
        content_type="research",
        status="active",
    )


def create_analysis(session, document_id):
    analysis = AIAnalysis(
        document_id=document_id,
        analysis_type="summary",
        provider="test",
        model_name="test-model",
        prompt_version="v1",
        schema_version="v1",
        structured_output={},
    )
    session.add(analysis)
    session.flush()
    return analysis


def test_user_library_lifecycle(db_session):
    document = create_document(db_session)
    repository = UserLibraryRepository(db_session)

    entry = repository.add(document_id=document.id)
    assert entry.status == "to_review"
    assert repository.get_by_document(document.id).id == entry.id

    updated = repository.update_status(document.id, "reading")
    assert updated.status == "reading"
    assert len(repository.list_entries(status="reading")) == 1

    assert repository.remove(document.id) is True
    assert repository.get_by_document(document.id) is None


def test_user_library_rejects_invalid_status(db_session):
    document = create_document(db_session)
    repository = UserLibraryRepository(db_session)

    with pytest.raises(ValueError):
        repository.add(document_id=document.id, status="invalid")


def test_note_crud(db_session):
    document = create_document(db_session)
    repository = NoteRepository(db_session)

    note = repository.create(
        document_id=document.id,
        title="Important",
        content="Remember this result",
    )
    assert repository.get_by_id(note.id).content == "Remember this result"
    assert len(repository.list_by_document(document.id)) == 1

    updated = repository.update(note.id, title="Updated", content="New content")
    assert updated.title == "Updated"
    assert updated.content == "New content"

    assert repository.delete(note.id) is True
    assert repository.get_by_id(note.id) is None


def test_tag_and_document_tag_lifecycle(db_session):
    document = create_document(db_session)
    tags = TagRepository(db_session)
    associations = DocumentTagRepository(db_session)

    tag = tags.create(name="Machine Learning")
    assert tags.get_by_name("Machine Learning").id == tag.id

    associations.assign(
        document_id=document.id,
        tag_id=tag.id,
    )
    assert associations.get(document.id, tag.id) is not None
    assert len(associations.list_by_document(document.id)) == 1
    assert len(associations.list_by_tag(tag.id)) == 1

    renamed = tags.rename(tag.id, "ML")
    assert renamed.name == "ML"

    assert associations.remove(document.id, tag.id) is True
    assert associations.get(document.id, tag.id) is None


def test_duplicate_tag_name_is_rejected(db_session):
    repository = TagRepository(db_session)
    repository.create(name="AI")

    with pytest.raises(IntegrityError):
        repository.create(name="AI")


def test_duplicate_document_tag_is_rejected(db_session):
    document = create_document(db_session)
    tag = TagRepository(db_session).create(name="Research")
    repository = DocumentTagRepository(db_session)

    repository.assign(document_id=document.id, tag_id=tag.id)

    with pytest.raises(IntegrityError):
        repository.assign(document_id=document.id, tag_id=tag.id)


def test_job_claim_and_completion(db_session):
    repository = JobRepository(db_session)
    now = datetime.now(UTC)

    job = repository.create(
        job_type="ingestion",
        payload={"source": "arxiv"},
        scheduled_at=now - timedelta(minutes=1),
    )

    claimed = repository.claim_next(now=now, lease_seconds=60)
    assert claimed.id == job.id
    assert claimed.status == "running"
    assert claimed.attempts == 1
    assert claimed.locked_until is not None

    completed = repository.mark_completed(job.id)
    assert completed.status == "completed"
    assert completed.locked_until is None
    assert repository.claim_next(now=now) is None


def test_job_claim_skips_future_jobs(db_session):
    repository = JobRepository(db_session)
    now = datetime.now(UTC)

    repository.create(
        job_type="future",
        scheduled_at=now + timedelta(hours=1),
    )

    assert repository.claim_next(now=now) is None


def test_job_failure_can_be_retried(db_session):
    repository = JobRepository(db_session)
    now = datetime.now(UTC)

    job = repository.create(
        job_type="retryable",
        scheduled_at=now - timedelta(minutes=1),
        max_attempts=3,
    )

    claimed = repository.claim_next(now=now)
    assert claimed.id == job.id

    retry_at = now + timedelta(minutes=5)
    failed = repository.mark_failed(
        job.id,
        error_message="Temporary error",
        retry_at=retry_at,
    )

    assert failed.status == "pending"
    assert failed.scheduled_at == retry_at
    assert failed.locked_until is None
    assert failed.error_message == "Temporary error"


def test_job_failure_becomes_terminal_without_retry(db_session):
    repository = JobRepository(db_session)
    now = datetime.now(UTC)

    job = repository.create(
        job_type="non-retryable",
        scheduled_at=now - timedelta(minutes=1),
        max_attempts=1,
    )

    repository.claim_next(now=now)
    failed = repository.mark_failed(job.id, error_message="Permanent error")

    assert failed.status == "failed"
    assert failed.finished_at is not None


def test_ai_usage_creation_and_totals(db_session):
    document = create_document(db_session)
    analysis = create_analysis(db_session, document.id)
    repository = AIUsageRepository(db_session)

    usage = repository.create(
        analysis_id=analysis.id,
        provider="openai",
        model_name="test-model",
        input_tokens=100,
        output_tokens=50,
        estimated_cost=Decimal("0.01250000"),
    )

    assert repository.get_by_id(usage.id).input_tokens == 100
    assert len(repository.list_by_analysis(analysis.id)) == 1
    assert len(repository.list_by_provider("openai")) == 1

    totals = repository.get_totals()
    assert totals["input_tokens"] == 100
    assert totals["output_tokens"] == 50
    assert totals["estimated_cost"] == Decimal("0.01250000")


def test_ai_usage_rejects_negative_tokens(db_session):
    document = create_document(db_session)
    analysis = create_analysis(db_session, document.id)
    repository = AIUsageRepository(db_session)

    with pytest.raises(ValueError):
        repository.create(
            analysis_id=analysis.id,
            provider="openai",
            model_name="test-model",
            input_tokens=-1,
        )
