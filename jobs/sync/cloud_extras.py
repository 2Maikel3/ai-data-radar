"""Cloud-only tables that feed the mobile web (``mobile/``).

Digests live as Markdown files and alerts are computed from ``config/alerts.toml``,
so neither is in the local database. The sync copies them into two tables that
exist only in the Supabase copy:

* ``cloud_digests``: one row per digest file (daily or weekly), upserted by name;
* ``cloud_alert_matches``: the current matches of each alert over the last days.
  It is derived data, so each sync replaces it whole in one transaction.

The local database and files are only read.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import (
    Column,
    DateTime,
    Engine,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    delete,
    insert,
)
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from backend.app.services import radar_queries as queries
from intelligence.alerts.matcher import Alert, document_authors

ALERT_DAYS = 14
MAX_MATCHES_PER_ALERT = 30
_DAILY = re.compile(r"\d{4}-\d{2}-\d{2}\.md")
_WEEKLY = re.compile(r"\d{4}-W\d{2}\.md")

metadata = MetaData()

cloud_digests = Table(
    "cloud_digests",
    metadata,
    Column("name", String(32), primary_key=True),  # e.g. 2026-12-12 or 2026-W50
    Column("kind", String(8), nullable=False),  # daily | weekly
    Column("markdown", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

cloud_alert_matches = Table(
    "cloud_alert_matches",
    metadata,
    Column("alert_name", String(200), primary_key=True),
    Column("document_id", Uuid, primary_key=True),
    Column("position", Integer, nullable=False),
    Column("total", Integer, nullable=False),  # matches of the alert, all of them
    Column("computed_at", DateTime(timezone=True), nullable=False),
)


def digest_rows(directory: Path, now: datetime | None = None) -> list[dict]:
    """Every daily (``YYYY-MM-DD.md``) and weekly (``weekly/YYYY-Www.md``) digest."""
    now = now or datetime.now(UTC)
    found: list[tuple[Path, str]] = []
    if directory.is_dir():
        found += [
            (p, "daily") for p in directory.glob("*.md") if _DAILY.fullmatch(p.name)
        ]
    weekly = directory / "weekly"
    if weekly.is_dir():
        found += [
            (p, "weekly") for p in weekly.glob("*.md") if _WEEKLY.fullmatch(p.name)
        ]
    return [
        {
            "name": path.stem,
            "kind": kind,
            "markdown": path.read_text(encoding="utf-8"),
            "updated_at": now,
        }
        for path, kind in sorted(found)
    ]


def alert_rows(
    session: Session, alerts: list[Alert], now: datetime | None = None
) -> list[dict]:
    """Matches of each alert among documents of the last ``ALERT_DAYS`` days."""
    now = now or datetime.now(UTC)
    if not alerts:
        return []
    items = queries.documents_since(session, now - timedelta(days=ALERT_DAYS))
    rows: list[dict] = []
    for alert in alerts:
        hits = [
            item.document
            for item in items
            if alert.matches(
                item.document.title,
                item.document.abstract,
                document_authors(item.document.raw_metadata),
            )
        ]
        rows += [
            {
                "alert_name": alert.name,
                "document_id": document.id,
                "position": position,
                "total": len(hits),
                "computed_at": now,
            }
            for position, document in enumerate(hits[:MAX_MATCHES_PER_ALERT])
        ]
    return rows


def sync_extras(
    session: Session, dest: Engine, digest_dir: Path, alerts: list[Alert]
) -> dict[str, int]:
    digests = digest_rows(digest_dir)
    matches = alert_rows(session, alerts)
    flavour = postgresql if dest.dialect.name == "postgresql" else sqlite
    with dest.begin() as connection:
        if digests:
            statement = flavour.insert(cloud_digests)
            connection.execute(
                statement.on_conflict_do_update(
                    index_elements=["name"],
                    set_={
                        "kind": statement.excluded.kind,
                        "markdown": statement.excluded.markdown,
                        "updated_at": statement.excluded.updated_at,
                    },
                ),
                digests,
            )
        connection.execute(delete(cloud_alert_matches))
        if matches:
            connection.execute(insert(cloud_alert_matches), matches)
    return {"cloud_digests": len(digests), "cloud_alert_matches": len(matches)}
