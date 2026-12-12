"""Check that a backup is restorable, without touching the live database.

    python -m jobs.maintenance.verify_backup storage/backups/<file>.db

Opens the backup read-only and verifies: SQLite integrity, the Alembic
revision, document and embedding counts, and that the full-text index answers
queries. To restore: stop the app, move the live database aside
(``mv storage/ai_data_radar.db storage/ai_data_radar.broken.db``), copy the
backup to ``storage/ai_data_radar.db`` and start the app again.
"""

from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class BackupReport:
    integrity: str
    revision: str | None
    documents: int
    embeddings: int
    fts_documents: int | None
    problems: list[str]

    @property
    def ok(self) -> bool:
        return not self.problems


def _count(con: sqlite3.Connection, table: str) -> int:
    return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def verify_backup(path: Path) -> BackupReport:
    if not path.exists():
        raise FileNotFoundError(path)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    problems: list[str] = []
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            problems.append(f"integrity_check: {integrity}")
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
        revision = None
        if "alembic_version" in tables:
            row = con.execute("SELECT version_num FROM alembic_version").fetchone()
            revision = row[0] if row else None
        else:
            problems.append("alembic_version table is missing")
        documents = _count(con, "documents") if "documents" in tables else 0
        if documents == 0:
            problems.append("no documents")
        embeddings = (
            _count(con, "document_embeddings") if "document_embeddings" in tables else 0
        )
        fts_documents = None
        if "documents_fts" in tables:
            fts_documents = _count(con, "documents_fts")
            if fts_documents != documents:
                problems.append(
                    f"FTS index has {fts_documents} rows for {documents} documents"
                )
    finally:
        con.close()
    return BackupReport(
        integrity, revision, documents, embeddings, fts_documents, problems
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    report = verify_backup(parser.parse_args(argv).backup)
    print(
        f"integrity={report.integrity} revision={report.revision} "
        f"documents={report.documents} embeddings={report.embeddings} "
        f"fts={report.fts_documents}"
    )
    for problem in report.problems:
        print(f"PROBLEM: {problem}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
