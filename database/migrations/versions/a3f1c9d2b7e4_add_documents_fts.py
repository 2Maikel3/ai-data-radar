"""add documents full-text index (SQLite FTS5)

Revision ID: a3f1c9d2b7e4
Revises: fbdeaf3ea9c4
Create Date: 2026-12-12 11:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

from database.fts import create_fts, drop_fts

# revision identifiers, used by Alembic.
revision: str = "a3f1c9d2b7e4"
down_revision: str | Sequence[str] | None = "fbdeaf3ea9c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the FTS5 index and backfill it. SQLite only."""
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        create_fts(connection)


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        drop_fts(connection)
