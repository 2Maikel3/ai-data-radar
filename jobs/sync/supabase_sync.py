"""One-way mirror of the local SQLite database into the Supabase (Postgres) copy.

    python -m jobs.sync.supabase_sync

The local database stays the master. Needs ``SUPABASE_DB_URL`` in ``.env``
(Supabase > Connect > the "Session pooler" URI; the password stays in ``.env``,
never in chat or git). Rows are copied table by table in dependency order:

* immutable tables (versions, contents, analyses, usage, evidence, runs) are
  inserted only when missing, so the daily sync moves just what is new;
* mutable tables are upserted;
* embeddings go to pgvector ``vector(1024)`` and are re-sent only when the
  text hash changed.

Nothing is ever deleted in the mirrored tables (the derived alert matches are
replaced whole, see ``cloud_extras``), and the local database is only read.
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, Table, create_engine, insert, select, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

import database.models  # noqa: F401
from backend.app.core.config import settings
from database.base import Base
from intelligence.embeddings import vectors

logger = logging.getLogger("jobs.sync.supabase_sync")

IMMUTABLE = {
    "document_versions",
    "document_contents",
    "ai_analyses",
    "ai_usage",
    "analysis_evidence",
    "ingestion_runs",
    "document_identifiers",
}
BATCH = 300
EMBEDDINGS = "document_embeddings"


@dataclass(frozen=True, slots=True)
class SyncStats:
    inserted: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.inserted.values())


def cloud_engine(url: str) -> Engine:
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


def _aware(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _clean(row: dict) -> dict:
    return {key: _aware(value) for key, value in row.items()}


def _key(value) -> str:
    """UUID as 32 hex chars, whatever the driver returns (dashed, hex or UUID)."""
    return str(value).replace("-", "")


def _pk_names(table: Table) -> list[str]:
    return [c.name for c in table.primary_key.columns]


def _upsert(dest: Engine, table: Table, rows: list[dict], *, update: bool) -> None:
    flavour = postgresql if dest.dialect.name == "postgresql" else sqlite
    statement = flavour.insert(table)
    pks = _pk_names(table)
    if update:
        changed = {
            c.name: statement.excluded[c.name]
            for c in table.columns
            if c.name not in pks
        }
        statement = (
            statement.on_conflict_do_update(index_elements=pks, set_=changed)
            if changed
            else statement.on_conflict_do_nothing(index_elements=pks)
        )
    else:
        statement = statement.on_conflict_do_nothing()
    with dest.begin() as connection:
        connection.execute(statement, rows)


def _existing_keys(dest: Engine, table: Table) -> set[tuple]:
    pks = [table.c[name] for name in _pk_names(table)]
    with dest.connect() as connection:
        return {tuple(row) for row in connection.execute(select(*pks))}


def _sync_embeddings(source: Session, dest: Engine) -> int:
    table = Base.metadata.tables[EMBEDDINGS]
    with dest.connect() as connection:
        remote = {
            (_key(d), m): h
            for d, m, h in connection.execute(
                text(
                    "SELECT document_id, model_name, content_hash FROM document_embeddings"
                )
            )
        }
    sent = 0
    batch: list[dict] = []

    def flush() -> None:
        nonlocal sent
        if not batch:
            return
        with dest.begin() as connection:
            if dest.dialect.name == "postgresql":
                connection.execute(
                    text(
                        "INSERT INTO document_embeddings "
                        "(id, document_id, model_name, dimensions, content_hash, vector, created_at) "
                        "VALUES (:id, :document_id, :model_name, :dimensions, :content_hash, "
                        "CAST(:vector AS extensions.vector), :created_at) "
                        "ON CONFLICT (document_id, model_name) DO UPDATE SET "
                        "dimensions = EXCLUDED.dimensions, content_hash = EXCLUDED.content_hash, "
                        "vector = EXCLUDED.vector, created_at = EXCLUDED.created_at"
                    ),
                    [
                        {
                            **r,
                            "vector": "["
                            + ",".join(f"{x:.7g}" for x in vectors.unpack(r["vector"]))
                            + "]",
                        }
                        for r in batch
                    ],
                )
            else:
                connection.execute(insert(table).prefix_with("OR REPLACE"), batch)
        sent += len(batch)
        batch.clear()

    for row in source.execute(select(table)).mappings():
        row = _clean(dict(row))
        if (
            remote.get((_key(row["document_id"]), row["model_name"]))
            == row["content_hash"]
        ):
            continue
        batch.append(row)
        if len(batch) >= BATCH:
            flush()
    flush()
    return sent


def sync(source: Session, dest: Engine) -> SyncStats:
    inserted: dict[str, int] = {}
    for table in Base.metadata.sorted_tables:
        if table.name == EMBEDDINGS:
            inserted[table.name] = _sync_embeddings(source, dest)
            continue
        known = _existing_keys(dest, table) if table.name in IMMUTABLE else None
        pks = _pk_names(table)
        count = 0
        batch: list[dict] = []
        for row in source.execute(select(table)).mappings():
            row = _clean(dict(row))
            if known is not None and tuple(row[k] for k in pks) in known:
                continue
            batch.append(row)
            if len(batch) >= BATCH:
                _upsert(dest, table, batch, update=known is None)
                count += len(batch)
                batch = []
        if batch:
            _upsert(dest, table, batch, update=known is None)
            count += len(batch)
        inserted[table.name] = count
        logger.info("%s: %d rows sent", table.name, count)
    return SyncStats(inserted)


def sync_all(source: Session, dest: Engine) -> SyncStats:
    """Mirror the tables, then the cloud-only digests and alert matches."""
    from intelligence.alerts.matcher import AlertsConfigError, load_alerts
    from jobs.sync.cloud_extras import sync_extras
    from jobs.sync.public_extras import sync_public

    stats = sync(source, dest)
    try:
        alerts = load_alerts()
    except AlertsConfigError as exc:
        logger.warning("alerts.toml ignored: %s", exc)
        alerts = []
    digest_dir = Path(settings.storage_dir) / "digests"
    extras = sync_extras(source, dest, digest_dir, alerts)
    published = sync_public(source, dest)
    return SyncStats({**stats.inserted, **extras, **published})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    if not settings.supabase_db_url:
        print("Falta SUPABASE_DB_URL en .env (ver docs/CLOUD.md)")
        return 1
    from database.session import SessionLocal

    dest = cloud_engine(settings.supabase_db_url)
    with SessionLocal() as session:
        stats = sync_all(session, dest)
    print(f"sent={stats.total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
