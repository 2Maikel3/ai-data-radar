"""Weekly digest: the week in numbers, the top documents and the trends.

Built only from data already in the database (relevance score, existing AI
summaries, entity counts). It calls no model, so it needs no Ollama and cannot
fail because of one.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.services import radar_queries as queries
from backend.app.services.trends import entity_trends
from intelligence.summarization.digest import EXCERPT_CHARS

TYPE_NAMES = {
    "research": "investigación",
    "release": "releases",
    "model": "modelos",
    "article": "artículos",
}
TOP_DOCUMENTS = 8
TOP_TRENDS = 8


def _excerpt(text: str | None) -> str | None:
    if not text or not text.strip():
        return None
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT_CHARS else flat[: EXCERPT_CHARS - 1] + "…"


def build_weekly_markdown(
    session: Session,
    *,
    now: datetime | None = None,
    days: int = 7,
    public: bool = False,
) -> str:
    """The weekly digest. ``public=True`` leaves out everything personal: the
    ranking ignores the user's liked topics and the saved-items section is dropped."""
    now = now or datetime.now(UTC)
    since = now - timedelta(days=days)
    items = queries.documents_since(session, since)
    liked = set() if public else queries.liked_topic_slugs(session)
    scored = sorted(
        ((queries.score_summary(i, liked), i) for i in items),
        key=lambda pair: pair[0].score,
        reverse=True,
    )

    counts: dict[str, int] = {}
    for item in items:
        counts[item.document.content_type] = (
            counts.get(item.document.content_type, 0) + 1
        )
    breakdown = ", ".join(
        f"{n} {TYPE_NAMES.get(kind, kind)}" for kind, n in sorted(counts.items())
    )

    lines = [
        f"# Resumen semanal · {since.date().isoformat()} a {now.date().isoformat()}",
        "",
        (
            "_Generado sin IA a partir de los datos del radar: la relevancia es una "
            "puntuación por reglas, no una medida de calidad; los resúmenes son los que "
            "ya había generado el modelo local._"
            if public
            else "_Generado sin IA a partir de tus datos: la relevancia es una puntuación "
            "por reglas, no una medida de calidad; los resúmenes son los que ya había "
            "generado el modelo local._"
        ),
        "",
        "## La semana en cifras",
        "",
        f"{len(items)} documentos nuevos" + (f" ({breakdown})." if breakdown else "."),
        "",
    ]
    if not items:
        return "\n".join(lines).rstrip() + "\n"

    lines += ["## Lo más relevante", ""]
    for relevance, item in scored[:TOP_DOCUMENTS]:
        doc = item.document
        title = (
            f"[{doc.title}]({doc.canonical_url})" if doc.canonical_url else doc.title
        )
        kind = TYPE_NAMES.get(doc.content_type, doc.content_type)
        lines.append(f"### {title}")
        topics = ", ".join(c.name for c in item.categories)
        lines.append(
            f"{kind.capitalize()} · relevancia {relevance.score}"
            + (f" · {topics}" if topics else "")
        )
        summary = (
            (item.ai_summary.structured_output or {}).get("summary")
            if item.ai_summary
            else None
        )
        if summary:
            lines += ["", f"**Resumen (IA):** {summary}"]
        elif excerpt := _excerpt(doc.abstract):
            lines += ["", f"**Extracto de la fuente:** {excerpt}"]
        lines.append("")

    trends = entity_trends(session, days=days, now=now, limit=TOP_TRENDS)
    if trends:
        lines += ["## De qué se ha hablado más", ""]
        for t in trends:
            change = (
                "nuevo esta semana"
                if t.is_new
                else f"{t.delta:+d} frente a la semana anterior"
            )
            lines.append(f"- **{t.name}**: {t.current} documentos ({change})")
        lines.append("")

    saved = [] if public else [i for i in items if i.library is not None]
    if saved:
        lines += ["## Lo que has guardado esta semana", ""]
        lines += [f"- {i.document.title} ({i.library.status})" for i in saved]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
