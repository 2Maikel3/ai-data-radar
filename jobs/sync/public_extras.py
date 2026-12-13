"""Public, read-only tables for the open web (``public-web/``).

Only these tables get a read policy for the anonymous Supabase role; the real
tables stay closed. They hold what the open site may show and nothing personal:
title, link, date, categories, a short excerpt, the AI summary (labelled as such
on the site), entity trends and the weekly digest built in ``public`` mode (no
liked-topic ranking, no saved items). No notes, library, alerts or full texts.

Derived data again: documents and trends are replaced whole on each sync, in one
transaction. Weekly digests are upserted by week and older weeks are kept.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    JSON,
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
from backend.app.services.trends import entity_trends
from intelligence.summarization.weekly import build_weekly_markdown

PUBLIC_DAYS = 60
EXCERPT_CHARS = 280
SUMMARY_CHARS = 600
TREND_PERIODS = (7, 14, 30)
TREND_LIMIT = 30

metadata = MetaData()

public_documents = Table(
    "public_documents",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("title", Text, nullable=False),
    Column("url", Text),
    Column("content_type", String(16), nullable=False),
    Column("published_at", DateTime(timezone=True)),
    Column("discovered_at", DateTime(timezone=True), nullable=False),
    Column("moment", DateTime(timezone=True), nullable=False),
    Column("excerpt", Text),
    Column("ai_summary", Text),
    Column("categories", JSON, nullable=False),  # [{"slug": ..., "name": ...}]
)

public_trends = Table(
    "public_trends",
    metadata,
    Column("period_days", Integer, primary_key=True),
    Column("rank", Integer, primary_key=True),
    Column("name", Text, nullable=False),
    Column("entity_type", String(32), nullable=False),
    Column("current_count", Integer, nullable=False),
    Column("previous_count", Integer, nullable=False),
    Column("examples", JSON, nullable=False),  # [{"id", "title", "url"}]
)

public_digests = Table(
    "public_digests",
    metadata,
    Column("name", String(16), primary_key=True),  # ISO week, e.g. 2026-W50
    Column("markdown", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


def _flat(text: str | None, limit: int) -> str | None:
    if not text or not text.strip():
        return None
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def document_rows(session: Session, now: datetime) -> list[dict]:
    rows = []
    for item in queries.documents_since(session, now - timedelta(days=PUBLIC_DAYS)):
        doc = item.document
        summary = (
            (item.ai_summary.structured_output or {}).get("summary")
            if item.ai_summary
            else None
        )
        published = _aware(doc.published_at)
        discovered = _aware(doc.discovered_at)
        rows.append(
            {
                "id": doc.id,
                "title": doc.title,
                "url": doc.canonical_url,
                "content_type": doc.content_type,
                "published_at": published,
                "discovered_at": discovered,
                "moment": published or discovered,
                "excerpt": _flat(doc.abstract, EXCERPT_CHARS),
                "ai_summary": _flat(summary, SUMMARY_CHARS),
                "categories": [
                    {"slug": c.slug, "name": c.name} for c in item.categories
                ],
            }
        )
    return rows


def trend_rows(session: Session, now: datetime) -> list[dict]:
    rows = []
    for days in TREND_PERIODS:
        for rank, trend in enumerate(
            entity_trends(session, days=days, now=now, limit=TREND_LIMIT)
        ):
            rows.append(
                {
                    "period_days": days,
                    "rank": rank,
                    "name": trend.name,
                    "entity_type": trend.entity_type,
                    "current_count": trend.current,
                    "previous_count": trend.previous,
                    "examples": [
                        {"id": i, "title": t, "url": u} for i, t, u in trend.examples
                    ],
                }
            )
    return rows


def digest_row(session: Session, now: datetime) -> dict:
    year, week, _ = now.isocalendar()
    return {
        "name": f"{year}-W{week:02d}",
        "markdown": build_weekly_markdown(session, now=now, public=True),
        "updated_at": now,
    }


def sync_public(
    session: Session, dest: Engine, now: datetime | None = None
) -> dict[str, int]:
    now = now or datetime.now(UTC)
    documents = document_rows(session, now)
    trends = trend_rows(session, now)
    digest = digest_row(session, now)
    flavour = postgresql if dest.dialect.name == "postgresql" else sqlite
    with dest.begin() as connection:
        connection.execute(delete(public_documents))
        if documents:
            connection.execute(insert(public_documents), documents)
        connection.execute(delete(public_trends))
        if trends:
            connection.execute(insert(public_trends), trends)
        statement = flavour.insert(public_digests)
        connection.execute(
            statement.on_conflict_do_update(
                index_elements=["name"],
                set_={
                    "markdown": statement.excluded.markdown,
                    "updated_at": statement.excluded.updated_at,
                },
            ),
            [digest],
        )
    return {
        "public_documents": len(documents),
        "public_trends": len(trends),
        "public_digests": 1,
    }
