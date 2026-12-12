from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from backend.app.services.trends import entity_trends
from database.models.document_entity import DocumentEntity
from database.models.entity import Entity
from database.repositories.document_repository import DocumentRepository
from intelligence.entities.tagger import (
    EntitiesConfigError,
    match_document,
    parse_rules,
    tag_documents,
)

RULES = parse_rules(
    {
        "entity": [
            {"name": "PyTorch", "type": "library"},
            {"name": "Ray", "type": "tool", "case_sensitive": True},
            {
                "name": "RAG",
                "type": "technique",
                "case_sensitive": True,
                "aliases": ["retrieval-augmented generation"],
            },
        ]
    }
)


def found(title, abstract=None):
    return {(r.name, f) for r, f in match_document(RULES, title, abstract)}


def test_matching_is_whole_word_and_respects_case():
    assert found("pytorch 3 released") == {("PyTorch", "title")}
    assert found("Ray tracing with GPUs") == {("Ray", "title")}
    assert found("array of rays and brayton") == set()  # no substring hits
    assert found("a rag doll") == set()  # case-sensitive entry
    assert found("About retrieval-augmented generation", None) == {("RAG", "title")}


def test_title_wins_over_abstract():
    assert found("PyTorch", "also PyTorch") == {("PyTorch", "title")}
    assert found("Something", "uses PyTorch") == {("PyTorch", "abstract")}


def test_bad_config_is_rejected():
    with pytest.raises(EntitiesConfigError):
        parse_rules({"entity": [{"name": "X", "type": "nope"}]})
    with pytest.raises(EntitiesConfigError):
        parse_rules(
            {"entity": [{"name": "X", "type": "tool"}, {"name": "x", "type": "tool"}]}
        )


def make_doc(session, title, when, abstract=None):
    return DocumentRepository(session).create(
        title=title,
        content_type="research",
        status="active",
        abstract=abstract,
        published_at=when,
    )


def test_tagging_is_idempotent(db_session):
    make_doc(db_session, "PyTorch tricks", datetime.now(UTC))
    first = tag_documents(db_session, RULES)
    second = tag_documents(db_session, RULES)
    assert (first.new_links, second.new_links) == (1, 0)
    assert db_session.scalar(select(func.count()).select_from(Entity)) == len(RULES)
    assert db_session.scalar(select(func.count()).select_from(DocumentEntity)) == 1


def test_trends_compare_periods(db_session):
    now = datetime(2026, 12, 12, tzinfo=UTC)
    make_doc(db_session, "PyTorch now 1", now - timedelta(days=1))
    make_doc(db_session, "PyTorch now 2", now - timedelta(days=3))
    make_doc(db_session, "PyTorch before", now - timedelta(days=9))
    make_doc(db_session, "Ray fresh", now - timedelta(days=2))
    make_doc(db_session, "PyTorch ancient", now - timedelta(days=60))
    make_doc(db_session, "PyTorch future", now + timedelta(days=2))
    tag_documents(db_session, RULES)

    result = {t.name: t for t in entity_trends(db_session, days=7, now=now)}

    assert (result["PyTorch"].current, result["PyTorch"].previous) == (2, 1)
    assert result["PyTorch"].delta == 1 and not result["PyTorch"].is_new
    assert result["Ray"].is_new
    assert [e[1] for e in result["PyTorch"].examples] == [
        "PyTorch now 1",
        "PyTorch now 2",
    ]
    assert "RAG" not in result
