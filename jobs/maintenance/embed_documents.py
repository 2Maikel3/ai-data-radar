"""Vectorize documents that have no embedding yet (or whose text changed).

    python -m jobs.maintenance.embed_documents [--model qwen3-embedding:0.6b]

Ollama is started for the run and stopped afterwards.
"""

from __future__ import annotations

import argparse
import logging

from backend.app.core.config import settings
from database.session import SessionLocal
from intelligence.embeddings.service import embed_missing
from intelligence.providers.ollama import OllamaProvider, OllamaServer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=settings.embedding_model)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)

    with OllamaServer() as server:
        if not server.start():
            print("Ollama no disponible")
            return 1
        with SessionLocal() as session, OllamaProvider(model_name=args.model) as client:
            stats = embed_missing(session, client, args.model, limit=args.limit)
    print(f"model={args.model} embedded={stats.embedded} unchanged={stats.unchanged}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
