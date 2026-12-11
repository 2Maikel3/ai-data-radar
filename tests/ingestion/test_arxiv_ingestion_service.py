from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.document_identifier import DocumentIdentifier
from database.models.document_source import DocumentSource
from database.models.document_version import DocumentVersion
from database.models.ingestion_run import IngestionRun
from database.models.source import Source
from ingestion.connectors.arxiv import ArxivRecord
from ingestion.pipeline.arxiv_service import ArxivIngestionService


def make_record(
    *,
    version="v1",
    title="A useful paper",
    arxiv_id="2501.01234",
    categories=("cs.AI",),
):
    return ArxivRecord(
        arxiv_id=arxiv_id,
        version=version,
        title=title,
        abstract="An abstract for testing.",
        abs_url=f"https://arxiv.org/abs/{arxiv_id}",
        pdf_url=f"https://arxiv.org/pdf/{arxiv_id}",
        published_at=datetime(2025, 1, 2, tzinfo=UTC),
        updated_at=datetime(2025, 1, 3, tzinfo=UTC),
        authors=("Ada Lovelace",),
        categories=categories,
        primary_category=categories[0] if categories else None,
        doi=None,
        journal_reference=None,
        comment=None,
    )


class FakeArxivClient:
    def __init__(self, records=None, error=None):
        self.records = records or []
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return None

    def search(self, **kwargs):
        if self.error:
            raise self.error
        return self.records


def make_service(db_session, records=None, error=None):
    return ArxivIngestionService(
        db_session,
        client_factory=lambda: FakeArxivClient(records=records, error=error),
    )


def count_rows(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_ingestion_creates_document_observation_and_version(db_session):
    service = make_service(db_session, [make_record()])

    result = service.run(search_query="cat:cs.AI", max_results=10)

    assert result.status == "completed"
    assert result.items_discovered == 1
    assert result.items_created == 1
    assert result.items_updated == 0
    assert result.items_skipped == 0

    assert count_rows(db_session, Source) == 1
    assert count_rows(db_session, IngestionRun) == 1
    assert count_rows(db_session, Document) == 1
    assert count_rows(db_session, DocumentIdentifier) == 1
    assert count_rows(db_session, DocumentSource) == 1
    assert count_rows(db_session, DocumentVersion) == 1

    document = db_session.scalar(select(Document))
    assert document.title == "A useful paper"
    assert document.content_type == "research"


def test_repeated_ingestion_is_idempotent(db_session):
    record = make_record()
    first = make_service(db_session, [record]).run(search_query="cat:cs.AI")
    second = make_service(db_session, [record]).run(search_query="cat:cs.AI")

    assert first.status == second.status == "completed"
    assert second.items_created == 0
    assert second.items_updated == 0
    assert second.items_skipped == 1

    assert count_rows(db_session, Source) == 1
    assert count_rows(db_session, Document) == 1
    assert count_rows(db_session, DocumentIdentifier) == 1
    assert count_rows(db_session, DocumentSource) == 1
    assert count_rows(db_session, DocumentVersion) == 1
    assert count_rows(db_session, IngestionRun) == 2


def test_new_arxiv_version_updates_existing_document(db_session):
    first = make_service(db_session, [make_record(version="v1")])
    second = make_service(db_session, [make_record(version="v2")])

    first.run(search_query="cat:cs.AI")
    result = second.run(search_query="cat:cs.AI")

    assert result.status == "completed"
    assert result.items_created == 0
    assert result.items_updated == 1
    assert result.items_skipped == 0

    assert count_rows(db_session, Document) == 1
    assert count_rows(db_session, DocumentIdentifier) == 1
    assert count_rows(db_session, DocumentSource) == 1
    assert count_rows(db_session, DocumentVersion) == 2


def test_changed_metadata_updates_existing_document(db_session):
    make_service(db_session, [make_record()]).run(search_query="cat:cs.AI")
    changed_record = make_record(title="An updated paper")
    result = make_service(db_session, [changed_record]).run(search_query="cat:cs.AI")

    assert result.items_updated == 1
    document = db_session.scalar(select(Document))
    assert document.title == "An updated paper"
    assert count_rows(db_session, Document) == 1


def test_api_failure_is_recorded_without_persisting_documents(db_session):
    result = make_service(
        db_session,
        error=RuntimeError("arXiv is temporarily unavailable"),
    ).run(search_query="cat:cs.AI")

    assert result.status == "failed"
    assert "temporarily unavailable" in result.error_message
    assert count_rows(db_session, Document) == 0
    assert count_rows(db_session, IngestionRun) == 1

    run = db_session.scalar(select(IngestionRun))
    assert run.status == "failed"
    assert run.finished_at is not None
    assert run.error_message == result.error_message


def test_empty_search_query_is_rejected_before_creating_source(db_session):
    service = make_service(db_session, [])

    with pytest.raises(ValueError, match="search_query cannot be empty"):
        service.run(search_query="   ")

    assert count_rows(db_session, Source) == 0
    assert count_rows(db_session, IngestionRun) == 0


def test_classic_identifiers_with_same_number_stay_separate(db_session):
    records = [
        make_record(arxiv_id="hep-th/9901001", title="A physics paper"),
        make_record(arxiv_id="math/9901001", title="A mathematics paper"),
    ]

    result = make_service(db_session, records).run(search_query="cat:hep-th")

    assert result.status == "completed"
    assert result.items_created == 2
    assert count_rows(db_session, Document) == 2
    assert count_rows(db_session, DocumentSource) == 2
    identifiers = db_session.scalars(
        select(DocumentIdentifier.identifier_value).order_by(
            DocumentIdentifier.identifier_value
        )
    ).all()
    assert identifiers == ["hep-th/9901001", "math/9901001"]
    titles = db_session.scalars(select(Document.title).order_by(Document.title)).all()
    assert titles == ["A mathematics paper", "A physics paper"]


def test_record_without_version_creates_no_version_row(db_session):
    result = make_service(db_session, [make_record(version=None)]).run(
        search_query="cat:cs.AI"
    )
    replay = make_service(db_session, [make_record(version=None)]).run(
        search_query="cat:cs.AI"
    )

    assert result.items_created == 1
    assert replay.items_skipped == 1
    assert count_rows(db_session, Document) == 1
    assert count_rows(db_session, DocumentVersion) == 0


def classified_slugs(session):
    statement = (
        select(Category.slug)
        .join(DocumentCategory, DocumentCategory.category_id == Category.id)
        .order_by(Category.slug)
    )
    return list(session.scalars(statement))


def test_ingestion_classifies_documents_from_arxiv_categories(db_session):
    record = make_record(categories=("cs.CL", "cs.LG", "q-bio.NC"))

    first = make_service(db_session, [record]).run(search_query="cat:cs.CL")
    second = make_service(db_session, [record]).run(search_query="cat:cs.CL")

    assert first.items_created == 1
    assert second.items_skipped == 1
    assert classified_slugs(db_session) == [
        "machine-learning",
        "natural-language-processing",
    ]


def test_changed_arxiv_categories_update_classification(db_session):
    make_service(db_session, [make_record(categories=("cs.AI",))]).run(
        search_query="cat:cs.AI"
    )

    result = make_service(db_session, [make_record(categories=("cs.CV",))]).run(
        search_query="cat:cs.AI"
    )

    assert result.items_updated == 1
    assert classified_slugs(db_session) == ["computer-vision"]
