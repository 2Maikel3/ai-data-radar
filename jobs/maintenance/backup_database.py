"""Consistent backup of the SQLite database, with verification and retention.

    python -m jobs.maintenance.backup_database [--keep 14]

Uses SQLite's online backup API (safe while the app is running, unlike
copying the file), checks the copy with ``PRAGMA integrity_check`` and prunes
old automatic backups. Backups made by hand (any other file name) are never
deleted. Backups contain the whole database: keep them local and private.
"""

from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from backend.app.core.config import settings

PREFIX = "ai_data_radar_auto_"
DEFAULT_KEEP = 14


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class BackupResult:
    path: Path
    size_bytes: int
    pruned: int


def sqlite_path(database_url: str) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        raise BackupError("Only file-based SQLite databases can be backed up here")
    return Path(url.database)


def backup_database(
    source: Path,
    directory: Path,
    *,
    keep: int = DEFAULT_KEEP,
    now: datetime | None = None,
) -> BackupResult:
    if not source.exists():
        raise BackupError(f"Database not found: {source}")
    if keep < 1:
        raise BackupError("keep must be at least 1")
    directory.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d_%H%M%S")
    target = directory / f"{PREFIX}{stamp}.db"
    if target.exists():
        raise BackupError(f"Backup already exists: {target.name}")

    temporary = target.with_suffix(".db.partial")
    with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as src:
        dest = sqlite3.connect(temporary)
        try:
            src.backup(dest)
            check = dest.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            dest.close()
    if check != "ok":
        temporary.unlink(missing_ok=True)
        raise BackupError(f"Backup failed integrity check: {check}")
    temporary.rename(target)

    old = sorted(directory.glob(f"{PREFIX}*.db"))[:-keep]
    for path in old:
        path.unlink()
    return BackupResult(target, target.stat().st_size, len(old))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP)
    parser.add_argument(
        "--dir", type=Path, default=Path(settings.storage_dir) / "backups"
    )
    args = parser.parse_args(argv)
    result = backup_database(
        sqlite_path(settings.database_url), args.dir, keep=args.keep
    )
    print(f"backup={result.path} size={result.size_bytes} pruned={result.pruned}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
