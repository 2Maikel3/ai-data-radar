from database.repositories.document_category_repository import (
    DocumentCategoryRepository,
)
from database.repositories.document_identifier_repository import (
    DocumentIdentifierRepository,
)
from database.repositories.document_repository import DocumentRepository
from jobs.maintenance.classify_arxiv_documents import backfill_arxiv_classifications


def create_arxiv_document(session, arxiv_id, raw_metadata):
    document = DocumentRepository(session).create(
        title=f"Paper {arxiv_id}",
        content_type="research",
        status="active",
        raw_metadata=raw_metadata,
    )
    DocumentIdentifierRepository(session).create(
        document_id=document.id,
        identifier_type="arxiv",
        identifier_value=arxiv_id,
    )
    return document


def test_backfill_classifies_existing_documents_idempotently(db_session):
    with_categories = create_arxiv_document(
        db_session, "2501.00001", {"categories": ["cs.AI", "cs.LG"]}
    )
    create_arxiv_document(db_session, "2501.00002", {"title": "no categories"})
    DocumentRepository(db_session).create(
        title="Not arXiv",
        content_type="research",
        status="active",
        raw_metadata={"categories": ["cs.AI"]},
    )

    first = backfill_arxiv_classifications(db_session)
    second = backfill_arxiv_classifications(db_session)

    assert first.documents_seen == 2
    assert first.documents_changed == 1
    assert first.documents_without_categories == 1
    assert second.documents_changed == 0
    assert (
        len(DocumentCategoryRepository(db_session).list_by_document(with_categories.id))
        == 2
    )
