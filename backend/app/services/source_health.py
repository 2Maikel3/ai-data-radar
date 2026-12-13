"""Which configured feeds look broken: failing recently, empty, or gone quiet."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_source import DocumentSource
from database.models.ingestion_run import IngestionRun
from database.models.source import Source

SILENT_AFTER_DAYS = 60
RECENT_RUNS = 3


@dataclass(frozen=True, slots=True)
class FeedHealth:
    name: str
    items: int
    last_item_at: datetime | None
    status: str  # ok | failing | empty | silent
    detail: str | None = None


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def feed_health(
    session: Session, feed_names: list[str], *, now: datetime | None = None
) -> list[FeedHealth]:
    now = now or datetime.now(UTC)
    feed_col = func.json_extract(DocumentSource.source_metadata, "$.feed")
    rows = session.execute(
        select(feed_col, func.count(), func.max(Document.published_at))
        .join(Document, Document.id == DocumentSource.document_id)
        .join(Source, Source.id == DocumentSource.source_id)
        .where(Source.connector_type == "feeds")
        .group_by(feed_col)
    ).all()
    stats = {name: (count, _utc(last)) for name, count, last in rows}

    runs = session.scalars(
        select(IngestionRun.error_message)
        .join(Source, Source.id == IngestionRun.source_id)
        .where(Source.connector_type == "feeds")
        .order_by(IngestionRun.started_at.desc())
        .limit(RECENT_RUNS)
    ).all()
    messages = [message or "" for message in runs]

    result = []
    for name in feed_names:
        count, last = stats.get(name, (0, None))
        failing = len(messages) == RECENT_RUNS and all(
            f"{name}:" in message for message in messages
        )
        if failing:
            status, detail = "failing", "falló en las últimas ejecuciones"
        elif count == 0:
            status, detail = "empty", "sin artículos todavía"
        elif last and now - last > timedelta(days=SILENT_AFTER_DAYS):
            status, detail = "silent", f"sin novedades desde {last.date()}"
        else:
            status, detail = "ok", None
        result.append(FeedHealth(name, count, last, status, detail))
    return result
