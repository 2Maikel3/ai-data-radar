from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from backend.app.services.radar_queries import build_fts_query, search_documents
from database.fts import FTS_TABLE, drop_fts
from database.repositories.document_repository import DocumentRepository

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def add(session, title, abstract=None, *, age=1, content_type="research"):
    return DocumentRepository(session).create(
        title=title,
        abstract=abstract,
        content_type=content_type,
        status="active",
        published_at=NOW - timedelta(days=age),
    )


def titles(session, text_query, **kwargs):
    items, total = search_documents(session, text=text_query, **kwargs)
    assert total == len(items) or kwargs.get("limit")
    return [i.document.title for i in items]


def test_build_fts_query_quotes_every_term():
    assert build_fts_query("transformer attention") == '"transformer"* AND "attention"*'
    assert build_fts_query("gpt-4 OR NEAR(x) -y") == (
        '"gpt"* AND "4"* AND "OR"* AND "NEAR"* AND "x"* AND "y"*'
    )
    assert build_fts_query('"; DROP') == '"DROP"*'
    assert build_fts_query("!!! ---") is None
    assert len(build_fts_query(" ".join(["a"] * 50)).split(" AND ")) == 12


def test_words_may_appear_anywhere_and_in_any_order(db_session):
    add(db_session, "Efficient attention for transformer models")
    add(db_session, "Unrelated paper", "A transformer is mentioned here only")

    assert titles(db_session, "transformer attention") == [
        "Efficient attention for transformer models"
    ]


def test_prefix_and_accent_insensitive_matching(db_session):
    add(db_session, "Aprendizaje automático en producción")

    assert titles(db_session, "automat") == ["Aprendizaje automático en producción"]
    assert titles(db_session, "automatico") == ["Aprendizaje automático en producción"]


def test_title_matches_rank_above_abstract_matches(db_session):
    add(db_session, "Something else", "diffusion models are discussed", age=0)
    add(db_session, "Diffusion models explained", "An overview.", age=5)

    assert titles(db_session, "diffusion") == [
        "Diffusion models explained",
        "Something else",
    ]


def test_operators_and_quotes_are_treated_as_plain_text(db_session):
    add(db_session, "cats and dogs")

    assert titles(db_session, 'cats OR "') == []
    assert titles(db_session, "cats") == ["cats and dogs"]
    assert titles(db_session, "!!!") == []


def test_index_follows_updates_and_deletes(db_session):
    document = add(db_session, "Old title")
    assert titles(db_session, "old") == ["Old title"]

    DocumentRepository(db_session).update(document.id, title="Brand new title")
    assert titles(db_session, "old") == []
    assert titles(db_session, "brand") == ["Brand new title"]

    db_session.delete(document)
    db_session.flush()
    assert titles(db_session, "brand") == []


def test_filters_combine_with_search_and_total_counts_matches(db_session):
    add(db_session, "graph learning", content_type="research")
    add(db_session, "graph database", content_type="release")
    add(db_session, "graph tools", content_type="release")

    items, total = search_documents(
        db_session, text="graph", content_type="release", limit=1
    )

    assert total == 2
    assert len(items) == 1


def test_falls_back_to_substring_search_without_the_index(db_session):
    add(db_session, "100% accurate")
    add(db_session, "other")
    drop_fts(db_session.connection())

    assert titles(db_session, "100%") == ["100% accurate"]
    assert titles(db_session, "ccura") == ["100% accurate"]  # substring, no prefix rule
    count = db_session.execute(
        text("SELECT COUNT(*) FROM sqlite_master WHERE name = :n"), {"n": FTS_TABLE}
    ).scalar_one()
    assert count == 0


@pytest.mark.parametrize("limit", [0, 101])
def test_limit_is_validated(db_session, limit):
    with pytest.raises(ValueError):
        search_documents(db_session, limit=limit)
