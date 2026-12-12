"""SQLite FTS5 full-text index over documents (title + abstract).

FTS5 is SQLite-specific. When the project moves to Postgres/Supabase this
module is replaced by a ``tsvector`` column and GIN index behind the same
``search_documents`` query function; nothing else should touch these tables.

The index keeps its own copy of the text (keyed by ``doc_id``) instead of
using external content, because a table without an integer primary key can
change its implicit rowids on VACUUM. Triggers keep the copy in sync.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

FTS_TABLE = "documents_fts"

_STATEMENTS = (
    f"""
    CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5(
        doc_id UNINDEXED,
        title,
        abstract,
        tokenize = 'unicode61 remove_diacritics 2'
    )
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ai AFTER INSERT ON documents
    BEGIN
        INSERT INTO {FTS_TABLE}(doc_id, title, abstract)
        VALUES (new.id, new.title, COALESCE(new.abstract, ''));
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_au
    AFTER UPDATE OF title, abstract ON documents
    BEGIN
        DELETE FROM {FTS_TABLE} WHERE doc_id = old.id;
        INSERT INTO {FTS_TABLE}(doc_id, title, abstract)
        VALUES (new.id, new.title, COALESCE(new.abstract, ''));
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ad AFTER DELETE ON documents
    BEGIN
        DELETE FROM {FTS_TABLE} WHERE doc_id = old.id;
    END
    """,
)


def create_fts(connection: Connection) -> None:
    """Create the index and its triggers (idempotent) and backfill it."""
    for statement in _STATEMENTS:
        connection.execute(text(statement))
    connection.execute(
        text(
            f"""
            INSERT INTO {FTS_TABLE}(doc_id, title, abstract)
            SELECT id, title, COALESCE(abstract, '') FROM documents
            WHERE id NOT IN (SELECT doc_id FROM {FTS_TABLE})
            """
        )
    )


def drop_fts(connection: Connection) -> None:
    for suffix in ("ai", "au", "ad"):
        connection.execute(text(f"DROP TRIGGER IF EXISTS {FTS_TABLE}_{suffix}"))
    connection.execute(text(f"DROP TABLE IF EXISTS {FTS_TABLE}"))


def fts_available(connection: Connection) -> bool:
    if connection.dialect.name != "sqlite":
        return False
    row = connection.execute(
        text("SELECT 1 FROM sqlite_master WHERE name = :name"),
        {"name": FTS_TABLE},
    ).first()
    return row is not None
