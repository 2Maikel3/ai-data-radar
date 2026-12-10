from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from database.repositories.document_identifier_repository import (
    DocumentIdentifierRepository,
)
from database.repositories.document_repository import DocumentRepository


def create_test_document(db_session, title="Test document"):
    return DocumentRepository(db_session).create(
        title=title,
        content_type="research",
        status="new",
    )


def test_create_document_identifier(db_session):
    document = create_test_document(db_session)
    repository = DocumentIdentifierRepository(db_session)

    identifier = repository.create(
        document_id=document.id,
        identifier_type="doi",
        identifier_value="10.1234/example",
    )

    assert identifier.id is not None
    assert identifier.document_id == document.id
    assert identifier.identifier_type == "doi"
    assert identifier.identifier_value == "10.1234/example"


def test_get_identifier_by_id(db_session):
    document = create_test_document(db_session)
    repository = DocumentIdentifierRepository(db_session)

    created = repository.create(
        document_id=document.id,
        identifier_type="arxiv",
        identifier_value="1706.03762",
    )

    retrieved = repository.get_by_id(created.id)

    assert retrieved is not None
    assert retrieved.id == created.id


def test_get_identifier_by_type_and_value(db_session):
    document = create_test_document(db_session)
    repository = DocumentIdentifierRepository(db_session)

    repository.create(
        document_id=document.id,
        identifier_type="doi",
        identifier_value="10.1234/example",
    )

    identifier = repository.get_by_identifier(
        identifier_type="doi",
        identifier_value="10.1234/example",
    )

    assert identifier is not None
    assert identifier.document_id == document.id


def test_get_document_by_identifier(db_session):
    document = create_test_document(db_session)
    repository = DocumentIdentifierRepository(db_session)

    repository.create(
        document_id=document.id,
        identifier_type="arxiv",
        identifier_value="1706.03762",
    )

    retrieved = repository.get_document_by_identifier(
        identifier_type="arxiv",
        identifier_value="1706.03762",
    )

    assert retrieved is not None
    assert retrieved.id == document.id


def test_list_identifiers_by_document(db_session):
    document = create_test_document(db_session)
    repository = DocumentIdentifierRepository(db_session)

    repository.create(
        document_id=document.id,
        identifier_type="doi",
        identifier_value="10.1234/example",
    )

    repository.create(
        document_id=document.id,
        identifier_type="arxiv",
        identifier_value="1706.03762",
    )

    identifiers = repository.list_by_document(document.id)

    assert len(identifiers) == 2
    assert [item.identifier_type for item in identifiers] == [
        "arxiv",
        "doi",
    ]


def test_get_nonexistent_identifier(db_session):
    repository = DocumentIdentifierRepository(db_session)

    assert (
        repository.get_by_identifier(
            identifier_type="doi",
            identifier_value="10.9999/nonexistent",
        )
        is None
    )


def test_get_document_by_nonexistent_identifier(db_session):
    repository = DocumentIdentifierRepository(db_session)

    assert (
        repository.get_document_by_identifier(
            identifier_type="doi",
            identifier_value="10.9999/nonexistent",
        )
        is None
    )


def test_get_nonexistent_identifier_by_id(db_session):
    repository = DocumentIdentifierRepository(db_session)

    assert repository.get_by_id(uuid4()) is None


def test_duplicate_identifier_is_rejected(db_session):
    document_one = create_test_document(
        db_session,
        title="Document one",
    )
    document_two = create_test_document(
        db_session,
        title="Document two",
    )

    repository = DocumentIdentifierRepository(db_session)

    repository.create(
        document_id=document_one.id,
        identifier_type="doi",
        identifier_value="10.1234/duplicate",
    )

    with pytest.raises(IntegrityError):
        repository.create(
            document_id=document_two.id,
            identifier_type="doi",
            identifier_value="10.1234/duplicate",
        )
