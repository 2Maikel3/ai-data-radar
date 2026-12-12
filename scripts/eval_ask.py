"""Regression check for "Preguntar": retrieval hit rate and, optionally, answers.

    python scripts/eval_ask.py              # retrieval only (needs Ollama for embeddings)
    python scripts/eval_ask.py --answers    # also generates answers and checks "no info"

Read-only on the database. Starts and stops Ollama on its own.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.app.core.config import settings
from backend.app.services.rag import NO_INFO, RagService, _keywords, hybrid_retrieve
from database.session import SessionLocal
from intelligence.providers.ollama import OllamaProvider, OllamaServer

QUESTIONS = Path("docs/evals/ask_questions.toml")


def hit(sources, expect: list[str]) -> bool:
    for item in sources:
        text = f"{item.document.title} {item.document.abstract or ''}".lower()
        if any(term in text for term in expect):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true")
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    args = parser.parse_args()
    questions = tomllib.loads(args.questions.read_text(encoding="utf-8"))["q"]

    passed = total = 0
    with OllamaServer() as server:
        if not server.start():
            print("Ollama no disponible")
            return 1
        with (
            SessionLocal() as session,
            OllamaProvider(model_name=settings.summary_model) as provider,
        ):
            rag = RagService(
                type("Src", (), {"provider": lambda self: _Ctx(provider)})(),
                settings.embedding_model,
            )
            for entry in questions:
                question, expect = entry["question"], entry["expect"]
                keywords = _keywords(provider, question)
                sources = hybrid_retrieve(
                    session, provider, question, keywords, settings.embedding_model
                )
                if expect:
                    ok = hit(sources, expect)
                    detail = f"retrieval {'OK' if ok else 'MISS'}"
                else:
                    ok, detail = True, "negative (retrieval not scored)"
                if args.answers:
                    answer = rag.ask(session, question)
                    no_info = answer.answer == NO_INFO
                    answer_ok = no_info if not expect else not no_info
                    ok = ok and answer_ok
                    detail += f", answer {'OK' if answer_ok else 'WRONG'}"
                total += 1
                passed += ok
                print(f"{'PASS' if ok else 'FAIL'}  {question}  [{detail}]")
    print(f"\n{passed}/{total} passed")
    return 0 if passed == total else 1


class _Ctx:
    def __init__(self, provider):
        self.provider = provider

    def __enter__(self):
        return self.provider

    def __exit__(self, *exc):
        return None


if __name__ == "__main__":
    raise SystemExit(main())
