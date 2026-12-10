from uuid import uuid4

import pytest

from database.repositories.document_repository import DocumentRepository


def test_create_document(db_session):
    repository = DocumentRepository(db_session)

    document = repository.create(
        title="Attention Is All You Need",
        content_type="research",
        status="new",
        abstract="A research paper about Transformers.",
        canonical_url="https://arxiv.org/abs/1706.03762",
    )

    assert document.id is not None
    assert document.title == "Attention Is All You Need"
    assert document.content_type == "research"
    assert document.status == "new"
    assert document.discovered_at is not None
    assert document.created_at is not None


def test_get_document_by_id(db_session):
    repository = DocumentRepository(db_session)

    created = repository.create(
        title="Test document",
        content_type="article",
        status="new",
    )

    retrieved = repository.get_by_id(created.id)

    assert retrieved is not None
    assert retrieved.id == created.id


def test_get_nonexistent_document(db_session):
    repository = DocumentRepository(db_session)

    assert repository.get_by_id(uuid4()) is None


def test_list_documents_with_filters(db_session):
    repository = DocumentRepository(db_session)

    repository.create(
        title="Research paper",
        content_type="research",
        status="new",
    )

    repository.create(
        title="Model release",
        content_type="model",
        status="new",
    )

    repository.create(
        title="Saved article",
        content_type="article",
        status="saved",
    )

    research_documents = repository.list_documents(content_type="research")

    new_documents = repository.list_documents(status="new")

    assert len(research_documents) == 1
    assert research_documents[0].title == "Research paper"
    assert len(new_documents) == 2


def test_list_documents_pagination(db_session):
    repository = DocumentRepository(db_session)

    for title in ["Alpha", "Beta", "Gamma"]:
        repository.create(
            title=title,
            content_type="research",
            status="new",
        )

    first_page = repository.list_documents(limit=2)
    second_page = repository.list_documents(limit=2, offset=2)

    assert len(first_page) == 2
    assert len(second_page) == 1


@pytest.mark.parametrize(
    ("limit", "offset"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
    ],
)
def test_list_documents_rejects_invalid_pagination(
    db_session,
    limit,
    offset,
):
    repository = DocumentRepository(db_session)

    with pytest.raises(ValueError):
        repository.list_documents(limit=limit, offset=offset)


def test_list_by_canonical_url(db_session):
    repository = DocumentRepository(db_session)

    url = "https://example.com/article"

    repository.create(
        title="Article one",
        content_type="article",
        status="new",
        canonical_url=url,
    )

    repository.create(
        title="Article two",
        content_type="article",
        status="new",
        canonical_url=url,
    )

    documents = repository.list_by_canonical_url(url)

    assert len(documents) == 2


def test_update_document(db_session):
    repository = DocumentRepository(db_session)

    document = repository.create(
        title="Original title",
        content_type="research",
        status="new",
    )

    updated = repository.update(
        document.id,
        title="Updated title",
        abstract="Updated abstract",
        language="en",
        raw_metadata={"source": "arxiv"},
    )

    assert updated is not None
    assert updated.title == "Updated title"
    assert updated.abstract == "Updated abstract"
    assert updated.language == "en"
    assert updated.raw_metadata == {"source": "arxiv"}


def test_update_rejects_unsupported_fields(db_session):
    repository = DocumentRepository(db_session)

    document = repository.create(
        title="Test document",
        content_type="research",
        status="new",
    )

    with pytest.raises(ValueError):
        repository.update(document.id, id=uuid4())


def test_update_nonexistent_document(db_session):
    repository = DocumentRepository(db_session)

    result = repository.update(
        uuid4(),
        title="Updated title",
    )

    assert result is None
