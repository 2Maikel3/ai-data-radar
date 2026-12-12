import sqlite3

import pytest

from jobs.maintenance.verify_backup import verify_backup


def make(path, *, documents=2, fts=2, revision="abc"):
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE alembic_version (version_num TEXT)")
        if revision:
            con.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
        con.execute("CREATE TABLE documents (id INTEGER)")
        con.executemany(
            "INSERT INTO documents VALUES (?)", [(i,) for i in range(documents)]
        )
        con.execute("CREATE TABLE document_embeddings (id INTEGER)")
        con.execute("CREATE TABLE documents_fts (doc_id INTEGER)")
        con.executemany(
            "INSERT INTO documents_fts VALUES (?)", [(i,) for i in range(fts)]
        )
    return path


def test_good_backup_is_ok(tmp_path):
    report = verify_backup(make(tmp_path / "b.db"))
    assert report.ok and report.documents == 2 and report.revision == "abc"


def test_mismatching_fts_is_reported(tmp_path):
    report = verify_backup(make(tmp_path / "b.db", fts=1))
    assert not report.ok
    assert any("FTS" in p for p in report.problems)


def test_empty_database_is_reported(tmp_path):
    report = verify_backup(make(tmp_path / "b.db", documents=0, fts=0))
    assert "no documents" in report.problems


def test_missing_file_raises_and_is_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        verify_backup(tmp_path / "nope.db")
    assert not (tmp_path / "nope.db").exists()
