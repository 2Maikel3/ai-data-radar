from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from database.repositories.category_repository import CategoryRepository
from database.repositories.document_category_repository import (
    DocumentCategoryRepository,
)
from database.repositories.document_entity_repository import (
    DocumentEntityRepository,
)
from database.repositories.document_relation_repository import (
    DocumentRelationRepository,
)
from database.repositories.document_repository import DocumentRepository
from database.repositories.entity_repository import EntityRepository


def create_document(db_session, title="Test document"):
    return DocumentRepository(db_session).create(
        title=title,
        content_type="research",
        status="new",
    )


def test_category_hierarchy(db_session):
    repository = CategoryRepository(db_session)

    parent = repository.create(slug="machine-learning", name="Machine Learning")
    child = repository.create(
        slug="deep-learning",
        name="Deep Learning",
        parent_id=parent.id,
    )

    assert child.parent_id == parent.id
    assert repository.list_children(parent.id) == [child]
    assert repository.get_by_id(parent.id).name == "Machine Learning"


def test_update_category(db_session):
    repository = CategoryRepository(db_session)
    category = repository.create(slug="ai", name="AI")

    updated = repository.update(
        category.id,
        name="Artificial Intelligence",
        description="AI research",
    )

    assert updated.name == "Artificial Intelligence"
    assert updated.description == "AI research"


def test_category_update_rejects_invalid_fields(db_session):
    repository = CategoryRepository(db_session)
    category = repository.create(slug="ai", name="AI")

    with pytest.raises(ValueError):
        repository.update(category.id, id=uuid4())


def test_document_category_assignment(db_session):
    document = create_document(db_session)
    category = CategoryRepository(db_session).create(slug="ai", name="AI")
    repository = DocumentCategoryRepository(db_session)

    classification = repository.assign(
        document_id=document.id,
        category_id=category.id,
        classification_method="ai",
        confidence=Decimal("0.9500"),
    )

    assert classification.document_id == document.id
    assert classification.category_id == category.id
    assert classification.confidence == Decimal("0.9500")
    assert repository.get(document.id, category.id) == classification
    assert repository.list_by_document(document.id) == [classification]
    assert repository.list_by_category(category.id) == [classification]


def test_duplicate_document_category_is_rejected(db_session):
    document = create_document(db_session)
    category = CategoryRepository(db_session).create(slug="ai", name="AI")
    repository = DocumentCategoryRepository(db_session)

    repository.assign(
        document_id=document.id,
        category_id=category.id,
        classification_method="manual",
    )

    with pytest.raises(IntegrityError):
        repository.assign(
            document_id=document.id,
            category_id=category.id,
            classification_method="ai",
        )


def test_entity_creation_and_lookup(db_session):
    repository = EntityRepository(db_session)

    entity = repository.create(
        name="PyTorch",
        entity_type="framework",
        canonical_identifier="pytorch",
        description="Machine learning framework",
        entity_metadata={"language": "python"},
    )

    assert repository.get_by_id(entity.id) == entity
    assert repository.list_by_canonical_identifier("pytorch") == [entity]
    assert entity.entity_metadata == {"language": "python"}


def test_entity_filter_and_update(db_session):
    repository = EntityRepository(db_session)

    repository.create(name="PyTorch", entity_type="framework")
    entity = repository.create(name="BERT", entity_type="model")

    models = repository.list_entities(entity_type="model")
    updated = repository.update(entity.id, description="Language model")

    assert len(models) == 1
    assert models[0].name == "BERT"
    assert updated.description == "Language model"


def test_document_entity_relationship(db_session):
    document = create_document(db_session)
    entity = EntityRepository(db_session).create(
        name="Transformer",
        entity_type="architecture",
    )
    repository = DocumentEntityRepository(db_session)

    relationship = repository.create(
        document_id=document.id,
        entity_id=entity.id,
        relationship_type="uses",
        evidence_reference="Section 3",
    )

    assert (
        repository.get(
            document.id,
            entity.id,
            "uses",
        )
        == relationship
    )

    assert repository.list_by_document(document.id) == [relationship]
    assert repository.list_by_entity(entity.id) == [relationship]


def test_document_relation_creation_and_lookup(db_session):
    source = create_document(db_session, "Original paper")
    target = create_document(db_session, "Follow-up paper")
    repository = DocumentRelationRepository(db_session)

    relation = repository.create(
        source_document_id=source.id,
        target_document_id=target.id,
        relation_type="extends",
        confidence=0.95,
        evidence_reference="Introduction",
    )

    assert repository.get_by_id(relation.id) == relation
    assert repository.list_outgoing(source.id) == [relation]
    assert repository.list_incoming(target.id) == [relation]


def test_duplicate_document_relation_is_rejected(db_session):
    source = create_document(db_session, "Paper A")
    target = create_document(db_session, "Paper B")
    repository = DocumentRelationRepository(db_session)

    repository.create(
        source_document_id=source.id,
        target_document_id=target.id,
        relation_type="extends",
    )

    with pytest.raises(IntegrityError):
        repository.create(
            source_document_id=source.id,
            target_document_id=target.id,
            relation_type="extends",
        )


def test_document_cannot_be_related_to_itself(db_session):
    document = create_document(db_session)
    repository = DocumentRelationRepository(db_session)

    with pytest.raises(IntegrityError):
        repository.create(
            source_document_id=document.id,
            target_document_id=document.id,
            relation_type="references",
        )
