from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from database.repositories.document_repository import DocumentRepository
from database.repositories.document_version_repository import (
    DocumentVersionRepository,
)


def create_document(db_session):
    return DocumentRepository(db_session).create(
        title="Test research",
        content_type="research",
        status="new",
    )


def test_create_version(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    version = repository.create(
        document_id=document.id,
        version_identifier="v1",
        content_hash="abc123",
        version_metadata={"source": "arxiv"},
    )

    assert version.id is not None
    assert version.document_id == document.id
    assert version.version_identifier == "v1"
    assert version.version_metadata == {"source": "arxiv"}
    assert version.retrieved_at is not None


def test_get_version_by_id(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    version = repository.create(
        document_id=document.id,
        version_identifier="v1",
    )

    assert repository.get_by_id(version.id) == version


def test_get_version_by_identifier(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    repository.create(
        document_id=document.id,
        version_identifier="v1",
    )

    result = repository.get_by_identifier(document.id, "v1")

    assert result is not None
    assert result.version_identifier == "v1"


def test_list_versions_by_document(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    repository.create(
        document_id=document.id,
        version_identifier="v2",
        published_at=datetime(2026, 2, 1, tzinfo=UTC),
    )
    repository.create(
        document_id=document.id,
        version_identifier="v1",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    versions = repository.list_by_document(document.id)

    assert len(versions) == 2
    assert [version.version_identifier for version in versions] == [
        "v1",
        "v2",
    ]


def test_get_latest_version(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    repository.create(
        document_id=document.id,
        version_identifier="v1",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    repository.create(
        document_id=document.id,
        version_identifier="v2",
        published_at=datetime(2026, 2, 1, tzinfo=UTC),
    )

    latest = repository.get_latest(document.id)

    assert latest is not None
    assert latest.version_identifier == "v2"


def test_get_latest_without_versions(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    assert repository.get_latest(document.id) is None


def test_duplicate_version_is_rejected(db_session):
    document = create_document(db_session)
    repository = DocumentVersionRepository(db_session)

    repository.create(
        document_id=document.id,
        version_identifier="v1",
    )

    with pytest.raises(IntegrityError):
        repository.create(
            document_id=document.id,
            version_identifier="v1",
        )


def test_get_nonexistent_version(db_session):
    repository = DocumentVersionRepository(db_session)

    assert repository.get_by_id(uuid4()) is None
