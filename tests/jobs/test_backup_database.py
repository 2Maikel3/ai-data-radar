import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from jobs.maintenance.backup_database import (
    BackupError,
    backup_database,
    sqlite_path,
)


def make_db(path: Path) -> Path:
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE t (x INTEGER)")
        con.executemany("INSERT INTO t VALUES (?)", [(1,), (2,), (3,)])
    return path


def test_backup_is_a_verified_consistent_copy(tmp_path):
    source = make_db(tmp_path / "db.sqlite")

    result = backup_database(source, tmp_path / "backups")

    with sqlite3.connect(result.path) as con:
        assert con.execute("SELECT count(*) FROM t").fetchone()[0] == 3
    assert not list((tmp_path / "backups").glob("*.partial"))


def test_prunes_old_automatic_backups_but_keeps_manual_ones(tmp_path):
    source = make_db(tmp_path / "db.sqlite")
    directory = tmp_path / "backups"
    directory.mkdir()
    manual = directory / "ai_data_radar_before_migration.db"
    manual.write_bytes(b"manual")
    start = datetime(2026, 1, 1, tzinfo=UTC)

    for day in range(4):
        backup_database(source, directory, keep=2, now=start + timedelta(days=day))

    automatic = sorted(p.name for p in directory.glob("ai_data_radar_auto_*.db"))
    assert automatic == [
        "ai_data_radar_auto_20260103_000000.db",
        "ai_data_radar_auto_20260104_000000.db",
    ]
    assert manual.exists()


def test_missing_database_is_an_error_and_creates_nothing(tmp_path):
    with pytest.raises(BackupError):
        backup_database(tmp_path / "nope.db", tmp_path / "backups")
    assert not (tmp_path / "nope.db").exists()


def test_sqlite_path_rejects_other_databases():
    assert sqlite_path("sqlite:///./storage/x.db") == Path("storage/x.db")
    with pytest.raises(BackupError):
        sqlite_path("postgresql://u:p@host/db")
    with pytest.raises(BackupError):
        sqlite_path("sqlite://")
