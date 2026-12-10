from decimal import Decimal
from uuid import uuid4

from database.repositories.ai_analysis_repository import AIAnalysisRepository
from database.repositories.document_repository import DocumentRepository


def create_document(db_session):
    return DocumentRepository(db_session).create(
        title="Test document",
        content_type="research",
        status="new",
    )


def create_analysis(repository, document_id, analysis_type="summary"):
    return repository.create(
        document_id=document_id,
        analysis_type=analysis_type,
        provider="openai",
        model_name="test-model",
        prompt_version="1.0",
        schema_version="1.0",
        structured_output={"summary": "Test summary"},
        confidence=Decimal("0.9500"),
    )


def test_create_ai_analysis(db_session):
    document = create_document(db_session)
    repository = AIAnalysisRepository(db_session)

    analysis = create_analysis(repository, document.id)

    assert analysis.id is not None
    assert analysis.document_id == document.id
    assert analysis.provider == "openai"
    assert analysis.structured_output == {"summary": "Test summary"}
    assert analysis.confidence == Decimal("0.9500")


def test_get_analysis_by_id(db_session):
    document = create_document(db_session)
    repository = AIAnalysisRepository(db_session)

    created = create_analysis(repository, document.id)

    assert repository.get_by_id(created.id) == created


def test_list_analyses_by_document_and_type(db_session):
    document = create_document(db_session)
    repository = AIAnalysisRepository(db_session)

    create_analysis(repository, document.id, "summary")
    create_analysis(repository, document.id, "classification")
    create_analysis(repository, document.id, "summary")

    summaries = repository.list_by_document(
        document.id,
        analysis_type="summary",
    )

    assert len(summaries) == 2
    assert all(item.analysis_type == "summary" for item in summaries)


def test_get_latest_analysis_by_type(db_session):
    document = create_document(db_session)
    repository = AIAnalysisRepository(db_session)

    create_analysis(repository, document.id)
    second = create_analysis(repository, document.id)

    latest = repository.get_latest_by_type(
        document.id,
        "summary",
    )

    assert latest is not None
    assert latest.id == second.id


def test_analysis_pagination_validation(db_session):
    document = create_document(db_session)
    repository = AIAnalysisRepository(db_session)

    for limit, offset in [(0, 0), (-1, 0), (10, -1)]:
        try:
            repository.list_by_document(
                document.id,
                limit=limit,
                offset=offset,
            )
        except ValueError:
            continue
        raise AssertionError("Invalid pagination was accepted")


def test_get_nonexistent_analysis(db_session):
    repository = AIAnalysisRepository(db_session)

    assert repository.get_by_id(uuid4()) is None
