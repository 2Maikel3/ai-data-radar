from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from database.repositories.document_repository import DocumentRepository
from database.repositories.document_source_repository import (
    DocumentSourceRepository,
)
from database.repositories.source_repository import SourceRepository


def create_test_document(db_session, title="Test document"):
    return DocumentRepository(db_session).create(
        title=title,
        content_type="research",
        status="new",
    )


def create_test_source(db_session, name="arXiv"):
    return SourceRepository(db_session).create(
        name=name,
        source_type="research",
        connector_type="arxiv",
    )


def test_create_document_source(db_session):
    document = create_test_document(db_session)
    source = create_test_source(db_session)
    repository = DocumentSourceRepository(db_session)

    observation = repository.create(
        document_id=document.id,
        source_id=source.id,
        external_id="1706.03762",
        source_url="https://arxiv.org/abs/1706.03762",
        source_metadata={"category": "cs.AI"},
    )

    assert observation.id is not None
    assert observation.document_id == document.id
    assert observation.source_id == source.id
    assert observation.external_id == "1706.03762"
    assert observation.first_seen_at is not None
    assert observation.last_seen_at is not None


def test_get_document_source_by_id(db_session):
    document = create_test_document(db_session)
    source = create_test_source(db_session)
    repository = DocumentSourceRepository(db_session)

    created = repository.create(
        document_id=document.id,
        source_id=source.id,
        external_id="1706.03762",
    )

    retrieved = repository.get_by_id(created.id)

    assert retrieved is not None
    assert retrieved.id == created.id


def test_get_by_source_external_id(db_session):
    document = create_test_document(db_session)
    source = create_test_source(db_session)
    repository = DocumentSourceRepository(db_session)

    repository.create(
        document_id=document.id,
        source_id=source.id,
        external_id="1706.03762",
    )

    observation = repository.get_by_source_external_id(
        source_id=source.id,
        external_id="1706.03762",
    )

    assert observation is not None
    assert observation.document_id == document.id


def test_list_observations_by_document(db_session):
    document = create_test_document(db_session)
    source_one = create_test_source(db_session, "arXiv")
    source_two = create_test_source(db_session, "OpenAlex")
    repository = DocumentSourceRepository(db_session)

    repository.create(
        document_id=document.id,
        source_id=source_one.id,
        external_id="1706.03762",
    )

    repository.create(
        document_id=document.id,
        source_id=source_two.id,
        external_id="W123456",
    )

    observations = repository.list_by_document(document.id)

    assert len(observations) == 2
    assert {item.source_id for item in observations} == {
        source_one.id,
        source_two.id,
    }


def test_list_observations_by_source(db_session):
    document_one = create_test_document(db_session, "Document one")
    document_two = create_test_document(db_session, "Document two")
    source = create_test_source(db_session)
    repository = DocumentSourceRepository(db_session)

    repository.create(
        document_id=document_one.id,
        source_id=source.id,
        external_id="id-1",
    )

    repository.create(
        document_id=document_two.id,
        source_id=source.id,
        external_id="id-2",
    )

    observations = repository.list_by_source(source.id)

    assert len(observations) == 2
    assert {item.document_id for item in observations} == {
        document_one.id,
        document_two.id,
    }


@pytest.mark.parametrize(
    ("limit", "offset"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
    ],
)
def test_list_by_source_rejects_invalid_pagination(
    db_session,
    limit,
    offset,
):
    repository = DocumentSourceRepository(db_session)

    with pytest.raises(ValueError):
        repository.list_by_source(
            uuid4(),
            limit=limit,
            offset=offset,
        )


def test_refresh_observation(db_session):
    document = create_test_document(db_session)
    source = create_test_source(db_session)
    repository = DocumentSourceRepository(db_session)

    observation = repository.create(
        document_id=document.id,
        source_id=source.id,
        external_id="1706.03762",
        source_url="https://old.example.com",
        source_metadata={"version": 1},
    )

    original_first_seen = observation.first_seen_at

    refreshed = repository.refresh_observation(
        observation.id,
        source_url="https://new.example.com",
        source_metadata={"version": 2},
    )

    assert refreshed is not None
    assert refreshed.first_seen_at == original_first_seen
    assert refreshed.last_seen_at >= original_first_seen
    assert refreshed.source_url == "https://new.example.com"
    assert refreshed.source_metadata == {"version": 2}


def test_get_nonexistent_observation(db_session):
    repository = DocumentSourceRepository(db_session)

    assert repository.get_by_id(uuid4()) is None


def test_get_nonexistent_source_external_id(db_session):
    repository = DocumentSourceRepository(db_session)

    assert (
        repository.get_by_source_external_id(
            source_id=uuid4(),
            external_id="nonexistent",
        )
        is None
    )


def test_refresh_nonexistent_observation(db_session):
    repository = DocumentSourceRepository(db_session)

    assert repository.refresh_observation(uuid4()) is None


def test_duplicate_source_external_id_is_rejected(db_session):
    document_one = create_test_document(db_session, "Document one")
    document_two = create_test_document(db_session, "Document two")
    source = create_test_source(db_session)

    repository = DocumentSourceRepository(db_session)

    repository.create(
        document_id=document_one.id,
        source_id=source.id,
        external_id="duplicate-id",
    )

    with pytest.raises(IntegrityError):
        repository.create(
            document_id=document_two.id,
            source_id=source.id,
            external_id="duplicate-id",
        )
