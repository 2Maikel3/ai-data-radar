from sqlalchemy import text
from sqlalchemy.orm import Session


def test_database_connection_works(db_session: Session):
    result = db_session.execute(text("SELECT 1")).scalar_one()

    assert result == 1


def test_sqlite_foreign_keys_are_enabled(db_session: Session):
    result = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()

    assert result == 1


def test_database_schema_is_created(db_session: Session):
    result = db_session.execute(
        text(
            "SELECT COUNT(*) "
            "FROM sqlite_master "
            "WHERE type = 'table' "
            "AND name != 'sqlite_sequence' "
            "AND name NOT LIKE 'documents_fts%'"
        )
    ).scalar_one()

    assert result == 21
