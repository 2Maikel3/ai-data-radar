"""Embed documents, store vectors in ``document_embeddings`` and search them."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_embedding import DocumentEmbedding
from intelligence.embeddings import vectors

MAX_TEXT_CHARS = 2000
BATCH_SIZE = 16
# Some models are trained with task prefixes; (query, document).
PREFIXES = {"nomic-embed-text": ("search_query: ", "search_document: ")}


class Embedder(Protocol):
    def embed(self, texts: list[str], *, model: str) -> list[list[float]]: ...


def _prefixes(model: str) -> tuple[str, str]:
    return PREFIXES.get(model.split(":")[0], ("", ""))


def document_text(document: Document) -> str:
    abstract = " ".join((document.abstract or "").split())[:MAX_TEXT_CHARS]
    return f"{document.title}\n\n{abstract}".strip()


def text_hash(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\x00{text}".encode()).hexdigest()


def embed_query(embedder: Embedder, model: str, text: str) -> list[float]:
    prefix = _prefixes(model)[0]
    return vectors.normalize(embedder.embed([prefix + text], model=model)[0])


@dataclass(frozen=True, slots=True)
class EmbedStats:
    embedded: int
    unchanged: int


def embed_missing(
    session: Session,
    embedder: Embedder,
    model: str,
    *,
    limit: int | None = None,
) -> EmbedStats:
    """Embed documents with no vector for ``model`` or whose text changed.

    The model is called outside any open transaction; each batch commits, so
    an interrupted run keeps what it finished and the next run resumes.
    """
    existing = dict(
        session.execute(
            select(DocumentEmbedding.document_id, DocumentEmbedding.content_hash).where(
                DocumentEmbedding.model_name == model
            )
        ).all()
    )
    pending: list[tuple[UUID, str, str]] = []
    for document in session.scalars(select(Document).order_by(Document.id)):
        text = document_text(document)
        digest = text_hash(model, text)
        if existing.get(document.id) != digest:
            pending.append((document.id, text, digest))
    unchanged = len(existing) - sum(1 for d, _, _ in pending if d in existing)
    if limit is not None:
        pending = pending[:limit]
    session.commit()

    doc_prefix = _prefixes(model)[1]
    done = 0
    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start : start + BATCH_SIZE]
        raw = embedder.embed([doc_prefix + text for _, text, _ in batch], model=model)
        with session.begin():
            for (document_id, _, digest), vector in zip(batch, raw, strict=True):
                unit = vectors.normalize(vector)
                row = session.scalar(
                    select(DocumentEmbedding).where(
                        DocumentEmbedding.document_id == document_id,
                        DocumentEmbedding.model_name == model,
                    )
                )
                if row is None:
                    row = DocumentEmbedding(document_id=document_id, model_name=model)
                    session.add(row)
                row.dimensions = len(unit)
                row.content_hash = digest
                row.vector = vectors.pack(unit)
        done += len(batch)
    return EmbedStats(embedded=done, unchanged=max(unchanged, 0))


def vector_search(
    session: Session, query_vector: list[float], model: str, *, limit: int = 20
) -> list[tuple[str, float]]:
    """Document ids (as strings) ranked by cosine similarity to the query."""
    rows = session.execute(
        select(DocumentEmbedding.document_id, DocumentEmbedding.vector).where(
            DocumentEmbedding.model_name == model
        )
    )
    candidates = ((str(doc_id), vectors.unpack(blob)) for doc_id, blob in rows)
    return vectors.rank(query_vector, candidates, limit=limit)
