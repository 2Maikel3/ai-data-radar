from uuid import UUID

import pytest
from sqlalchemy import func, select

from backend.app.services.rag import hybrid_retrieve
from database.models.document import Document
from database.models.document_embedding import DocumentEmbedding
from database.repositories.document_repository import DocumentRepository
from intelligence.embeddings import vectors
from intelligence.embeddings.service import (
    embed_missing,
    embed_query,
    vector_search,
)

TOPICS = {"video": [1.0, 0.0, 0.0], "tabular": [0.0, 1.0, 0.0], "other": [0, 0, 1.0]}


class FakeEmbedder:
    """Maps a text to a topic axis by keyword, so ranking is predictable."""

    def __init__(self):
        self.calls = []

    def embed(self, texts, *, model):
        self.calls.append(list(texts))
        out = []
        for text in texts:
            lowered = text.lower()
            if "video" in lowered or "vídeo" in lowered:
                out.append(TOPICS["video"])
            elif "tabular" in lowered or "tabla" in lowered:
                out.append(TOPICS["tabular"])
            else:
                out.append(TOPICS["other"])
        return out


def add(session, title, abstract=""):
    return DocumentRepository(session).create(
        title=title, content_type="research", status="active", abstract=abstract
    )


def count(session):
    return session.scalar(select(func.count()).select_from(DocumentEmbedding))


def test_pack_unpack_roundtrip_and_normalize():
    unit = vectors.normalize([3.0, 4.0])
    assert vectors.unpack(vectors.pack(unit)) == pytest.approx((0.6, 0.8))
    with pytest.raises(ValueError):
        vectors.normalize([0.0, 0.0])


def test_rank_orders_by_cosine():
    ranked = vectors.rank([1.0, 0.0], [("a", [0.0, 1.0]), ("b", [1.0, 0.0])], limit=1)
    assert ranked[0][0] == "b"


def test_rrf_prefers_ids_high_in_both_lists():
    fused = vectors.reciprocal_rank_fusion([["a", "b", "c"], ["c", "b", "d"]])
    assert {k for k, _ in fused[:2]} == {"b", "c"}


def test_embed_missing_is_idempotent_and_detects_changes(db_session):
    doc = add(db_session, "Video model", "about video")
    add(db_session, "Tabular model", "about tabular data")
    embedder = FakeEmbedder()

    first = embed_missing(db_session, embedder, "m")
    second = embed_missing(db_session, embedder, "m")

    assert (first.embedded, second.embedded) == (2, 0)
    assert count(db_session) == 2

    doc.abstract = "now about tabular things"
    db_session.commit()
    third = embed_missing(db_session, embedder, "m")
    assert third.embedded == 1 and count(db_session) == 2


def test_vector_search_ranks_by_meaning_and_filters_model(db_session):
    add(db_session, "Video generation", "video")
    add(db_session, "Tabular learning", "tabular")
    embedder = FakeEmbedder()
    embed_missing(db_session, embedder, "m")

    query = embed_query(embedder, "m", "preguntas sobre vídeo")
    ranked = vector_search(db_session, query, "m", limit=2)

    top = db_session.get(Document, UUID(ranked[0][0]))
    assert top.title == "Video generation"
    assert vector_search(db_session, query, "other-model") == []


def test_hybrid_merges_keyword_and_vector_hits(db_session):
    lexical = add(db_session, "Zebra benchmark", "zebra zebra")
    semantic = add(db_session, "Clips synthesis", "video clips")
    add(db_session, "Unrelated", "nothing")
    embedder = FakeEmbedder()
    embed_missing(db_session, embedder, "m")

    found = hybrid_retrieve(db_session, embedder, "vídeo", ["zebra"], "m", limit=5)

    ids = {item.document.id for item in found}
    assert {lexical.id, semantic.id} <= ids


def test_hybrid_without_vectors_falls_back_to_bm25(db_session):
    lexical = add(db_session, "Zebra benchmark", "zebra")
    found = hybrid_retrieve(
        db_session, FakeEmbedder(), "zebra?", ["zebra"], "m", limit=5
    )
    assert [i.document.id for i in found] == [lexical.id]


def test_relevance_breaks_ties_between_equally_good_matches(db_session):
    from datetime import UTC, datetime, timedelta

    repo = DocumentRepository(db_session)
    now = datetime.now(UTC)
    old = repo.create(
        title="zebra study old",
        content_type="research",
        status="active",
        abstract="zebra",
        published_at=now - timedelta(days=300),
    )
    fresh = repo.create(
        title="zebra study new",
        content_type="research",
        status="active",
        abstract="zebra",
        published_at=now,
    )

    found = hybrid_retrieve(
        db_session, FakeEmbedder(), "zebra", ["zebra"], None, limit=2
    )

    assert [i.document.id for i in found] == [fresh.id, old.id]
