"""Daily digest: short AI summaries of newly discovered documents.

Design rules (see CLAUDE.md and ADR-006/007):

- The digest never blocks ingestion and works without AI: when no provider is
  available, items are listed with a plain excerpt of their own text.
- Summaries only restate the supplied text. Documents without any text get no
  summary rather than an invented one.
- Every summary is stored as a versioned ``ai_analyses`` row with usage, so
  history is preserved. LLM calls happen outside the persistence transaction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models.ai_analysis import AIAnalysis
from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.document_source import DocumentSource
from database.repositories.ai_analysis_repository import AIAnalysisRepository
from database.repositories.ai_usage_repository import AIUsageRepository
from database.repositories.document_content_repository import get_full_text
from intelligence.providers.base import LLMProvider, LLMProviderError, LLMResult

logger = logging.getLogger(__name__)

ANALYSIS_TYPE = "digest_summary"
PROMPT_VERSION = "digest-summary-v1"
SCHEMA_VERSION = "digest-summary-v1"

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
}

SYSTEM_PROMPT = (
    "Eres un analista técnico que escribe para un científico de datos. "
    "Resume en español, en 2 frases como máximo, el documento que recibirás. "
    "Usa EXCLUSIVAMENTE la información del texto proporcionado: no añadas "
    "métricas, comparaciones, fechas ni capacidades que no aparezcan en él, "
    "y no afirmes que algo está listo para producción. "
    "Responde solo con un objeto JSON con la clave 'summary'."
)

MAX_INPUT_CHARS = 2500  # also applied by the on-demand summarizer
MAX_SUMMARY_CHARS = 600
EXCERPT_CHARS = 280

SECTION_TITLES: dict[str, str] = {
    "research": "Investigación (preprints de arXiv, sin revisión por pares)",
    "release": "Novedades de software (GitHub Releases)",
    "model": "Modelos en tendencia (Hugging Face)",
    "article": "Blogs, newsletters y comunidad",
}


@dataclass(frozen=True, slots=True)
class DigestLimits:
    research: int = 6
    release: int = 6
    model: int = 5
    article: int = 6

    def for_type(self, content_type: str) -> int:
        return getattr(self, content_type)


@dataclass(slots=True)
class DigestItem:
    document_id: UUID
    content_type: str
    title: str
    url: str | None
    categories: tuple[str, ...]
    text: str | None
    summary: str | None = None
    summary_model: str | None = None


@dataclass(slots=True)
class Digest:
    day: date
    items: list[DigestItem] = field(default_factory=list)
    ai_model: str | None = None
    ai_failures: int = 0
    ai_skipped_reason: str | None = None


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _recency(document: Document) -> datetime:
    return _as_utc(document.published_at or document.discovered_at)


def _trending_score(session: Session, document_id: UUID) -> int:
    metadata = session.scalar(
        select(DocumentSource.source_metadata)
        .where(DocumentSource.document_id == document_id)
        .limit(1)
    )
    score = (metadata or {}).get("trending_score")
    return score if isinstance(score, int) else 0


def select_candidates(
    session: Session,
    *,
    since: datetime,
    limits: DigestLimits,
) -> list[Document]:
    """Pick new, not-yet-summarized documents: a fixed quota per content type."""
    analysed = select(AIAnalysis.document_id).where(
        AIAnalysis.analysis_type == ANALYSIS_TYPE,
        AIAnalysis.prompt_version == PROMPT_VERSION,
    )

    chosen: list[Document] = []
    for content_type in SECTION_TITLES:
        documents = list(
            session.scalars(
                select(Document).where(
                    Document.content_type == content_type,
                    Document.status == "active",
                    Document.discovered_at >= since,
                    Document.id.not_in(analysed),
                )
            )
        )
        if content_type == "model":
            documents.sort(key=lambda d: _trending_score(session, d.id), reverse=True)
        else:
            if content_type == "release":
                documents = [
                    d for d in documents if not (d.raw_metadata or {}).get("prerelease")
                ]
            documents.sort(key=_recency, reverse=True)
        chosen.extend(documents[: limits.for_type(content_type)])
    return chosen


def source_text(session: Session, document: Document) -> str | None:
    """Text to summarize: the fetched full text if there is one, else the abstract."""
    text = get_full_text(session, document.id) or document.abstract
    text = (text or "").strip()
    return text[:MAX_INPUT_CHARS] if text else None


def _category_names(session: Session, document_id: UUID) -> tuple[str, ...]:
    names = session.scalars(
        select(Category.name)
        .join(DocumentCategory, DocumentCategory.category_id == Category.id)
        .where(DocumentCategory.document_id == document_id)
        .order_by(Category.name)
    )
    return tuple(names)


def _build_prompt(item: DigestItem) -> str:
    kind = {
        "research": "preprint de arXiv",
        "release": "release de software",
        "model": "modelo de Hugging Face",
        "article": "artículo de blog, newsletter o comunidad",
    }[item.content_type]
    return f"Tipo: {kind}\nTítulo: {item.title}\n\nTexto:\n{item.text}"


def _clean_summary(result: LLMResult) -> str:
    summary = result.data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise LLMProviderError("Model returned no summary")
    summary = " ".join(summary.split())
    return summary[:MAX_SUMMARY_CHARS]


def summarize_item(provider: LLMProvider, item: DigestItem) -> LLMResult:
    """Ask the model for a summary of ``item`` and return the cleaned result.

    ``result.data["summary"]`` is normalized. Raises ``LLMProviderError`` when
    the model output is unusable.
    """
    result = provider.generate_json(
        system=SYSTEM_PROMPT,
        prompt=_build_prompt(item),
        schema=SUMMARY_SCHEMA,
    )
    return LLMResult(
        data={"summary": _clean_summary(result)},
        provider=result.provider,
        model_name=result.model_name,
        usage=result.usage,
    )


def store_summary(session: Session, document_id: UUID, result: LLMResult) -> AIAnalysis:
    """Persist a summary and its usage. The caller owns the transaction."""
    analysis = AIAnalysisRepository(session).create(
        document_id=document_id,
        analysis_type=ANALYSIS_TYPE,
        provider=result.provider,
        model_name=result.model_name,
        prompt_version=PROMPT_VERSION,
        schema_version=SCHEMA_VERSION,
        structured_output={"summary": result.data["summary"]},
    )
    AIUsageRepository(session).create(
        analysis_id=analysis.id,
        provider=result.provider,
        model_name=result.model_name,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        estimated_cost=result.usage.estimated_cost,
    )
    return analysis


def build_digest(
    session: Session,
    provider: LLMProvider | None,
    *,
    since: datetime,
    day: date,
    limits: DigestLimits = DigestLimits(),
) -> Digest:
    """Select documents, summarize them (if a provider is given) and store results.

    The caller does not need an open transaction; this function commits the
    read transaction before any model call and writes in its own transaction.
    """
    digest = Digest(day=day)
    documents = select_candidates(session, since=since, limits=limits)

    for document in documents:
        text = source_text(session, document)
        digest.items.append(
            DigestItem(
                document_id=document.id,
                content_type=document.content_type,
                title=document.title,
                url=document.canonical_url,
                categories=_category_names(session, document.id),
                text=text,
            )
        )
    session.commit()  # end the read transaction before calling the model

    if provider is None:
        digest.ai_skipped_reason = "no hay un modelo de IA disponible"
        return digest

    digest.ai_model = f"{provider.provider_name}/{provider.model_name}"
    results: list[tuple[DigestItem, LLMResult]] = []
    for item in digest.items:
        if item.text is None:
            continue  # nothing to summarize: never invent content
        try:
            result = summarize_item(provider, item)
            item.summary = result.data["summary"]
        except LLMProviderError as exc:
            logger.warning("Summary failed for %s: %s", item.title, exc)
            digest.ai_failures += 1
            continue
        item.summary_model = digest.ai_model
        results.append((item, result))

    with session.begin():
        for item, result in results:
            store_summary(session, item.document_id, result)
    return digest


def _excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT_CHARS else flat[: EXCERPT_CHARS - 1] + "…"


def render_markdown(digest: Digest) -> str:
    lines = [f"# Radar de IA y datos · {digest.day.isoformat()}", ""]

    if digest.ai_model:
        lines.append(
            f"_Los resúmenes los genera un modelo local ({digest.ai_model}) a partir "
            "del texto de cada fuente. Son interpretación automática: revisa la "
            "fuente antes de fiarte._"
        )
    else:
        lines.append(
            f"_Sin resúmenes de IA ({digest.ai_skipped_reason or 'desactivados'}): "
            "se muestra un extracto del propio texto de cada fuente._"
        )
    if digest.ai_failures:
        lines.append(f"_No se pudo resumir {digest.ai_failures} elemento(s)._")
    lines.append("")

    if not digest.items:
        lines.append("No hay novedades nuevas desde el último digest.")
        return "\n".join(lines) + "\n"

    for content_type, section_title in SECTION_TITLES.items():
        items = [i for i in digest.items if i.content_type == content_type]
        if not items:
            continue
        lines += [f"## {section_title}", ""]
        for item in items:
            title = f"[{item.title}]({item.url})" if item.url else item.title
            lines.append(f"### {title}")
            if item.categories:
                lines.append(f"Temas: {', '.join(item.categories)}")
            if item.summary:
                lines.append("")
                lines.append(f"**Resumen (IA):** {item.summary}")
            elif item.text:
                lines.append("")
                lines.append(f"**Extracto de la fuente:** {_excerpt(item.text)}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
