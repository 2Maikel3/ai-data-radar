"""PostgreSQL (Supabase) schema for the cloud copy of the radar.

Generated from the same SQLAlchemy models as the local SQLite database, with
three differences: ``document_embeddings.vector`` is a pgvector ``vector(n)``,
full-text search uses a generated ``tsvector`` column on ``documents``, and
row-level security is enabled everywhere with no policies, so the public API
(anon/authenticated keys) can read nothing. Only the database owner (the sync
job's connection string) can read or write.
"""

from __future__ import annotations

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

import database.models  # noqa: F401  (register all tables)
from database.base import Base

EMBEDDING_DIMENSIONS = 1024


def cloud_ddl() -> list[str]:
    dialect = postgresql.dialect()
    statements = ["CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions"]
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect)).strip()
        if table.name == "document_embeddings":
            ddl = ddl.replace(
                "vector BYTEA NOT NULL",
                f"vector extensions.vector({EMBEDDING_DIMENSIONS}) NOT NULL",
            )
        statements.append(ddl)
        statements += [
            str(CreateIndex(index).compile(dialect=dialect)).strip()
            for index in table.indexes
        ]
    statements += [
        (
            "ALTER TABLE documents ADD COLUMN search tsvector GENERATED ALWAYS AS ("
            "setweight(to_tsvector('simple', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('simple', coalesce(abstract, '')), 'B')) STORED"
        ),
        "CREATE INDEX ix_documents_search ON documents USING gin (search)",
        (
            "CREATE INDEX ix_embeddings_vector ON document_embeddings "
            "USING hnsw (vector extensions.vector_cosine_ops)"
        ),
    ]
    statements += [
        f"ALTER TABLE {table.name} ENABLE ROW LEVEL SECURITY"
        for table in Base.metadata.sorted_tables
    ]
    return statements
