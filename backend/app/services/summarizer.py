"""On-demand summaries for a single document (the "Resumir" button).

Same prompt, schema and storage as the daily digest, so a summary made here
is a normal versioned ``ai_analyses`` row and the digest will not redo it.
The model only ever sees the document's own text; with no text there is
nothing to summarize and we say so instead of inventing content.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from database.models.ai_analysis import AIAnalysis
from database.models.document import Document
from database.repositories.ai_analysis_repository import AIAnalysisRepository
from intelligence.providers.base import LLMProvider, LLMProviderError
from intelligence.summarization.digest import (
    ANALYSIS_TYPE,
    MAX_INPUT_CHARS,
    DigestItem,
    store_summary,
    summarize_item,
)


class SummaryError(Exception):
    """Base class; ``status_code`` maps it to an HTTP response."""

    status_code = 500


class DocumentNotFound(SummaryError):
    status_code = 404


class NoTextToSummarize(SummaryError):
    status_code = 422


class SummaryUnavailable(SummaryError):
    status_code = 503


class ProviderSource(Protocol):
    def provider(self) -> AbstractContextManager[LLMProvider]: ...


class OnDemandSummarizer:
    def __init__(self, provider_source: ProviderSource) -> None:
        self.provider_source = provider_source

    def summarize(
        self,
        session: Session,
        document_id: UUID,
        *,
        force: bool = False,
    ) -> AIAnalysis:
        document = session.get(Document, document_id)
        if document is None:
            raise DocumentNotFound("Document not found")

        if not force:
            existing = AIAnalysisRepository(session).get_latest_by_type(
                document_id, ANALYSIS_TYPE
            )
            if existing is not None:
                return existing

        text = (document.abstract or "").strip()
        if not text:
            raise NoTextToSummarize("Este documento no tiene texto que resumir.")

        item = DigestItem(
            document_id=document.id,
            content_type=document.content_type,
            title=document.title,
            url=document.canonical_url,
            categories=(),
            text=text[:MAX_INPUT_CHARS],
        )
        session.commit()  # no open transaction while the model runs

        try:
            with self.provider_source.provider() as provider:
                result = summarize_item(provider, item)
        except LLMProviderError as exc:
            raise SummaryUnavailable(str(exc)) from exc

        with session.begin():
            return store_summary(session, document_id, result)
