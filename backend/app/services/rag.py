"""Ask questions about the collected documents (RAG).

Pipeline: the local model turns the question into English search keywords
(the corpus is mostly English), BM25 retrieves the best documents, and the
model answers using only those documents, citing them by number. Nothing is
stored: the answer is the model's interpretation of the retrieved sources.
If nothing is retrieved the model is not asked, so it cannot answer from
memory.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from backend.app.services import radar_queries as queries
from backend.app.services.summarizer import ProviderSource, SummaryUnavailable
from intelligence.providers.base import LLMProvider, LLMProviderError

PROMPT_VERSION = "rag-answer-v1"
TOP_K = 6
MAX_SOURCE_CHARS = 1200
NO_INFO = "No hay información suficiente en los documentos recopilados."

KEYWORDS_SCHEMA = {
    "type": "object",
    "properties": {"keywords": {"type": "array", "items": {"type": "string"}}},
    "required": ["keywords"],
}
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "related": {"type": "boolean"},
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["related", "answer", "sources"],
}
KEYWORDS_SYSTEM = (
    "Convierte la pregunta del usuario en 3 a 8 palabras clave de búsqueda "
    "en inglés (términos técnicos, nombres propios, sinónimos útiles). "
    "Responde solo con JSON."
)
ANSWER_SYSTEM = (
    "Eres un asistente que responde en español usando SOLO las fuentes "
    "numeradas, ordenadas de la más reciente a la más antigua. Primero decide "
    "'related': true si al menos una fuente trata el tema de la pregunta "
    "(aunque sea en parte o solo con novedades de versiones), false si "
    "ninguna lo trata. Si related es true, redacta en 'answer' 2 a 5 frases "
    "que resuman lo que dicen las fuentes relevantes, citando con [n] tras "
    "cada afirmación; no copies la pregunta ni inventes cifras, nombres o "
    "resultados; distingue lo que afirman los autores de un preprint de "
    "hechos establecidos. Si related es false, deja 'answer' vacío. En "
    "'sources' pon los números citados."
)
_STOPWORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "for", "to", "is", "are",
    "what", "which", "how", "about", "with", "new", "latest", "que", "qué",
    "cuál", "cuáles", "como", "cómo", "hay", "de", "la", "el", "los", "las",
    "en", "un", "una", "y", "o", "sobre", "con", "para", "por", "es", "son",
    "novedades", "últimas", "ultimas", "esta", "este", "semana",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class RagAnswer:
    answer: str
    keywords: list[str]
    sources: list[queries.DocumentSummary]
    cited: list[int]  # 1-based positions in ``sources``
    model_name: str | None


def _fallback_keywords(question: str) -> list[str]:
    words = re.findall(r"\w+", question.lower())
    return [w for w in words if w not in _STOPWORDS and len(w) > 2]


def _keywords(provider: LLMProvider, question: str) -> list[str]:
    try:
        data = provider.generate_json(
            system=KEYWORDS_SYSTEM, prompt=question, schema=KEYWORDS_SCHEMA
        ).data
        words = [str(w) for w in data.get("keywords", []) if str(w).strip()]
    except (LLMProviderError, AttributeError, TypeError):
        words = []
    return words or _fallback_keywords(question)


def _recency(item: queries.DocumentSummary):
    document = item.document
    moment = document.published_at or document.discovered_at
    return moment.replace(tzinfo=None) if moment else datetime.min


def _render_sources(sources: list[queries.DocumentSummary]) -> str:
    kinds = {"research": "preprint", "release": "release", "model": "modelo"}
    blocks = []
    for number, item in enumerate(sources, start=1):
        document = item.document
        text = " ".join((document.abstract or "").split())[:MAX_SOURCE_CHARS]
        kind = kinds.get(document.content_type, document.content_type)
        blocks.append(f"[{number}] ({kind}) {document.title}\n{text}")
    return "\n\n".join(blocks)


class RagService:
    def __init__(self, provider_source: ProviderSource) -> None:
        self.provider_source = provider_source

    def ask(self, session: Session, question: str) -> RagAnswer:
        question = question.strip()
        try:
            with self.provider_source.provider() as provider:
                keywords = _keywords(provider, question)
                sources = queries.retrieve_documents(session, keywords, limit=TOP_K)
                sources.sort(key=_recency, reverse=True)
                session.commit()  # end the read transaction before generating
                if not sources:
                    return RagAnswer(NO_INFO, keywords, [], [], provider.model_name)
                prompt = (
                    f"Fuentes:\n{_render_sources(sources)}\n\n"
                    f"Pregunta del usuario: {question}\n\nRespuesta:"
                )
                result = provider.generate_json(
                    system=ANSWER_SYSTEM, prompt=prompt, schema=ANSWER_SCHEMA
                )
        except LLMProviderError as exc:
            raise SummaryUnavailable(str(exc)) from exc

        answer = str(result.data.get("answer", "")).strip()
        if not result.data.get("related") or not answer:
            return RagAnswer(NO_INFO, keywords, [], [], result.model_name)
        cited = sorted(
            {
                n
                for n in result.data.get("sources", [])
                if isinstance(n, int) and 1 <= n <= len(sources)
            }
            | {
                int(n)
                for n in re.findall(r"\[(\d+)\]", answer)
                if 1 <= int(n) <= len(sources)
            }
        )
        return RagAnswer(answer, keywords, sources, cited, result.model_name)
