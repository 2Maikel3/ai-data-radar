"""Entity trends: how often each dictionary entity is mentioned this period vs the last."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database.models.document import Document
from database.models.document_entity import DocumentEntity
from database.models.entity import Entity

TOP_EXAMPLES = 3


@dataclass(slots=True)
class Trend:
    entity_id: str
    name: str
    entity_type: str
    current: int
    previous: int
    examples: list[tuple[str, str, str | None]] = field(
        default_factory=list
    )  # id, title, url

    @property
    def delta(self) -> int:
        return self.current - self.previous

    @property
    def is_new(self) -> bool:
        return self.previous == 0 and self.current > 0


def entity_trends(
    session: Session, *, days: int = 7, now: datetime | None = None, limit: int = 30
) -> list[Trend]:
    """Mentions in the last ``days`` days vs the ``days`` before, most active first.

    A document counts at its publication date, or at discovery when the source
    gives none. Counts are numbers of distinct documents, not of mentions.
    """
    now = now or datetime.now(UTC)
    start = (now - timedelta(days=days)).replace(tzinfo=None)
    previous_start = (now - timedelta(days=2 * days)).replace(tzinfo=None)
    moment = func.coalesce(Document.published_at, Document.discovered_at)

    rows = session.execute(
        select(
            Entity.id,
            Entity.name,
            Entity.entity_type,
            Document.id,
            Document.title,
            Document.canonical_url,
            moment,
        )
        .join(DocumentEntity, DocumentEntity.entity_id == Entity.id)
        .join(Document, Document.id == DocumentEntity.document_id)
        .where(moment >= previous_start)
        .order_by(moment.desc())
    ).all()

    trends: dict[str, Trend] = {}
    for entity_id, name, kind, doc_id, title, url, when in rows:
        when = when.replace(tzinfo=None) if when.tzinfo else when
        if when > now.replace(tzinfo=None):
            continue
        trend = trends.setdefault(
            str(entity_id), Trend(str(entity_id), name, kind, 0, 0)
        )
        if when >= start:
            trend.current += 1
            if len(trend.examples) < TOP_EXAMPLES:
                trend.examples.append((str(doc_id), title, url))
        else:
            trend.previous += 1

    active = [t for t in trends.values() if t.current > 0]
    active.sort(key=lambda t: (t.current, t.delta), reverse=True)
    return active[:limit]
