from sqlalchemy import func, select

from database.models.category import Category
from database.repositories.category_repository import CategoryRepository
from database.repositories.document_category_repository import (
    DocumentCategoryRepository,
)
from database.repositories.document_repository import DocumentRepository
from intelligence.classification.arxiv_classifier import (
    CLASSIFICATION_METHOD,
    ArxivCategoryClassifier,
    sync_taxonomy,
)
from intelligence.classification.arxiv_mapping import (
    ARXIV_CATEGORY_TO_TAXONOMY,
    map_arxiv_categories,
)
from intelligence.classification.taxonomy import TAXONOMY, taxonomy_by_slug


def create_document(session):
    return DocumentRepository(session).create(
        title="Paper",
        content_type="research",
        status="active",
    )


def slugs_for(session, document_id):
    categories = CategoryRepository(session)
    return sorted(
        categories.get_by_id(assignment.category_id).slug
        for assignment in DocumentCategoryRepository(session).list_by_document(
            document_id
        )
    )


def test_taxonomy_is_consistent():
    nodes = taxonomy_by_slug()
    assert len(nodes) == len(TAXONOMY)

    declared: set[str] = set()
    for node in TAXONOMY:
        if node.parent_slug is not None:
            assert node.parent_slug in declared
        declared.add(node.slug)


def test_every_mapping_targets_an_existing_slug():
    nodes = taxonomy_by_slug()
    assert set(ARXIV_CATEGORY_TO_TAXONOMY.values()) <= nodes.keys()


def test_map_arxiv_categories_dedupes_and_ignores_unknown():
    assert map_arxiv_categories(["cs.LG", "stat.ML", "q-bio.NC", " cs.CL "]) == [
        "machine-learning",
        "natural-language-processing",
    ]
    assert map_arxiv_categories([]) == []


def test_sync_taxonomy_is_idempotent_and_builds_hierarchy(db_session):
    first = sync_taxonomy(db_session)
    second = sync_taxonomy(db_session)

    assert first.created == len(TAXONOMY)
    assert second.created == 0
    assert second.updated == 0
    assert db_session.scalar(select(func.count()).select_from(Category)) == len(
        TAXONOMY
    )

    repository = CategoryRepository(db_session)
    nlp = repository.get_by_slug("natural-language-processing")
    assert nlp.parent.slug == "artificial-intelligence"


def test_sync_taxonomy_updates_renamed_category(db_session):
    sync_taxonomy(db_session)
    repository = CategoryRepository(db_session)
    category = repository.get_by_slug("databases")
    repository.update(category.id, name="Old name")

    result = sync_taxonomy(db_session)

    assert result.updated == 1
    assert repository.get_by_slug("databases").name == "Databases"


def test_classifier_assigns_mapped_categories(db_session):
    document = create_document(db_session)

    changed = ArxivCategoryClassifier(db_session).classify(
        document.id, ["cs.CL", "cs.LG", "physics.optics"]
    )

    assert changed is True
    assert slugs_for(db_session, document.id) == [
        "machine-learning",
        "natural-language-processing",
    ]
    assignment = DocumentCategoryRepository(db_session).list_by_document(document.id)[0]
    assert assignment.classification_method == CLASSIFICATION_METHOD
    assert assignment.confidence is None


def test_classifier_is_idempotent(db_session):
    document = create_document(db_session)
    classifier = ArxivCategoryClassifier(db_session)

    classifier.classify(document.id, ["cs.AI"])

    assert classifier.classify(document.id, ["cs.AI"]) is False
    assert slugs_for(db_session, document.id) == ["artificial-intelligence"]


def test_classifier_removes_stale_mapping_but_keeps_other_methods(db_session):
    document = create_document(db_session)
    classifier = ArxivCategoryClassifier(db_session)
    classifier.classify(document.id, ["cs.AI", "cs.CV"])

    manual = CategoryRepository(db_session).get_by_slug("data-engineering")
    DocumentCategoryRepository(db_session).assign(
        document_id=document.id,
        category_id=manual.id,
        classification_method="manual",
    )

    assert classifier.classify(document.id, ["cs.AI"]) is True
    assert slugs_for(db_session, document.id) == [
        "artificial-intelligence",
        "data-engineering",
    ]


def test_classifier_does_not_overwrite_existing_manual_assignment(db_session):
    document = create_document(db_session)
    sync_taxonomy(db_session)
    category = CategoryRepository(db_session).get_by_slug("artificial-intelligence")
    DocumentCategoryRepository(db_session).assign(
        document_id=document.id,
        category_id=category.id,
        classification_method="manual",
    )

    assert ArxivCategoryClassifier(db_session).classify(document.id, ["cs.AI"]) is False
    assignment = DocumentCategoryRepository(db_session).get(document.id, category.id)
    assert assignment.classification_method == "manual"
