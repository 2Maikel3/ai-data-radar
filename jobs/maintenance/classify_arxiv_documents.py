"""Backfill taxonomy categories for already-ingested arXiv documents.

Reads the arXiv categories preserved in each document's ``raw_metadata``;
no network access. Idempotent: safe to run repeatedly.

Usage:
    python -m jobs.maintenance.classify_arxiv_documents
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_identifier import DocumentIdentifier
from intelligence.classification.arxiv_classifier import (
    ArxivCategoryClassifier,
    sync_taxonomy,
)

ARXIV_IDENTIFIER_TYPE = "arxiv"


@dataclass(frozen=True, slots=True)
class BackfillResult:
    documents_seen: int
    documents_changed: int
    documents_without_categories: int


def backfill_arxiv_classifications(session: Session) -> BackfillResult:
    """Classify every arXiv document. The caller owns the transaction."""
    sync_taxonomy(session)
    classifier = ArxivCategoryClassifier(session)

    statement = (
        select(Document)
        .join(DocumentIdentifier, DocumentIdentifier.document_id == Document.id)
        .where(DocumentIdentifier.identifier_type == ARXIV_IDENTIFIER_TYPE)
        .order_by(Document.id)
    )

    seen = changed = without_categories = 0
    for document in session.scalars(statement):
        seen += 1
        categories = (document.raw_metadata or {}).get("categories")
        if not categories:
            without_categories += 1
            continue
        if classifier.classify(document.id, categories):
            changed += 1

    return BackfillResult(
        documents_seen=seen,
        documents_changed=changed,
        documents_without_categories=without_categories,
    )


def main() -> None:
    from database.session import SessionLocal

    with SessionLocal() as session, session.begin():
        result = backfill_arxiv_classifications(session)

    print(
        f"seen={result.documents_seen} changed={result.documents_changed} "
        f"without_categories={result.documents_without_categories}"
    )


if __name__ == "__main__":
    main()
