import pytest

from database.repositories.document_content_repository import (
    DocumentContentRepository,
)
from database.repositories.document_repository import DocumentRepository
from database.repositories.document_version_repository import (
    DocumentVersionRepository,
)


def create_version(db_session):
    document = DocumentRepository(db_session).create(
        title="Test document",
        content_type="research",
        status="new",
    )
    return DocumentVersionRepository(db_session).create(
        document_id=document.id,
        version_identifier="v1",
    )


def test_create_document_content(db_session):
    version = create_version(db_session)
    repository = DocumentContentRepository(db_session)

    content = repository.create(
        document_version_id=version.id,
        content_format="markdown",
        content_text="# Research",
        content_hash="abc123",
        extraction_status="completed",
    )

    assert content.id is not None
    assert content.document_version_id == version.id
    assert content.content_text == "# Research"
    assert content.extraction_status == "completed"


def test_list_content_by_version(db_session):
    version = create_version(db_session)
    repository = DocumentContentRepository(db_session)

    repository.create(
        document_version_id=version.id,
        content_format="markdown",
        content_text="Content",
    )
    repository.create(
        document_version_id=version.id,
        content_format="html",
        storage_uri="storage/document.html",
    )

    contents = repository.list_by_version(version.id)

    assert len(contents) == 2


def test_update_document_content(db_session):
    version = create_version(db_session)
    repository = DocumentContentRepository(db_session)

    content = repository.create(
        document_version_id=version.id,
        content_format="markdown",
    )

    updated = repository.update(
        content.id,
        content_text="# Extracted content",
        extraction_status="completed",
    )

    assert updated is not None
    assert updated.content_text == "# Extracted content"
    assert updated.extraction_status == "completed"


def test_update_rejects_unsupported_fields(db_session):
    version = create_version(db_session)
    repository = DocumentContentRepository(db_session)

    content = repository.create(
        document_version_id=version.id,
        content_format="markdown",
    )

    with pytest.raises(ValueError):
        repository.update(content.id, id=content.id)


def test_get_nonexistent_content(db_session):
    from uuid import uuid4

    repository = DocumentContentRepository(db_session)

    assert repository.get_by_id(uuid4()) is None
