"""Rule-based classification of documents from their arXiv categories.

No AI involved: this is a deterministic lookup, so it can run inside the
ingestion transaction. Repositories only flush; callers own the commit.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from database.repositories.category_repository import CategoryRepository
from database.repositories.document_category_repository import (
    DocumentCategoryRepository,
)
from intelligence.classification.arxiv_mapping import map_arxiv_categories
from intelligence.classification.taxonomy import TAXONOMY

CLASSIFICATION_METHOD = "arxiv_category_mapping"


@dataclass(frozen=True, slots=True)
class TaxonomySyncResult:
    created: int
    updated: int


def sync_taxonomy(session: Session) -> TaxonomySyncResult:
    """Upsert the code-defined taxonomy into ``categories`` by slug.

    Idempotent. Categories that exist in the database but not in code are
    left untouched (never deleted automatically).
    """
    repository = CategoryRepository(session)
    created = updated = 0
    ids_by_slug: dict[str, UUID] = {}

    for node in TAXONOMY:
        parent_id = ids_by_slug[node.parent_slug] if node.parent_slug else None
        category = repository.get_by_slug(node.slug)

        if category is None:
            category = repository.create(
                slug=node.slug,
                name=node.name,
                parent_id=parent_id,
                description=node.description,
            )
            created += 1
        else:
            changes = {
                field: value
                for field, value in (
                    ("name", node.name),
                    ("parent_id", parent_id),
                    ("description", node.description),
                )
                if getattr(category, field) != value
            }
            if changes:
                repository.update(category.id, **changes)
                updated += 1

        ids_by_slug[node.slug] = category.id

    return TaxonomySyncResult(created=created, updated=updated)


class ArxivCategoryClassifier:
    """Assign taxonomy categories to a document from its arXiv codes."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.categories = CategoryRepository(session)
        self.assignments = DocumentCategoryRepository(session)
        self._ids_by_slug: dict[str, UUID] | None = None

    def classify(self, document_id: UUID, arxiv_categories: Iterable[str]) -> bool:
        """Make the document's mapping-based categories match its arXiv codes.

        Assignments made by other methods (manual, AI) are never touched.
        Returns True when anything changed.
        """
        ids_by_slug = self._category_ids()
        desired = {ids_by_slug[slug] for slug in map_arxiv_categories(arxiv_categories)}

        current = {
            assignment.category_id: assignment
            for assignment in self.assignments.list_by_document(document_id)
        }
        changed = False

        for category_id, assignment in current.items():
            if (
                assignment.classification_method == CLASSIFICATION_METHOD
                and category_id not in desired
            ):
                self.assignments.remove(document_id, category_id)
                changed = True

        for category_id in desired - current.keys():
            self.assignments.assign(
                document_id=document_id,
                category_id=category_id,
                classification_method=CLASSIFICATION_METHOD,
                confidence=None,
            )
            changed = True

        return changed

    def _category_ids(self) -> dict[str, UUID]:
        if self._ids_by_slug is None:
            sync_taxonomy(self.session)
            self._ids_by_slug = {
                category.slug: category.id
                for category in self.categories.list_categories()
            }
        return self._ids_by_slug
