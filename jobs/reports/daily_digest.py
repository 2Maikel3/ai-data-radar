"""Generate the daily digest as a Markdown file.

Runs after ingestion. Uses a local Ollama model when available; otherwise it
still writes a digest with plain excerpts. Never touches ingestion state.

Usage:
    python -m jobs.reports.daily_digest
    python -m jobs.reports.daily_digest --since-hours 48 --model qwen3:4b
"""

from __future__ import annotations

import argparse
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.core.config import settings
from intelligence.providers.base import LLMProvider
from intelligence.providers.ollama import (
    OllamaProvider,
    OllamaServer,
)
from intelligence.summarization.digest import (
    Digest,
    DigestLimits,
    build_digest,
    render_markdown,
)

logger = logging.getLogger("jobs.reports.daily_digest")

DEFAULT_OUTPUT_DIR = Path(settings.storage_dir) / "digests"


def generate_digest(
    session: Session,
    provider: LLMProvider | None,
    *,
    since_hours: int = 36,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    now: datetime | None = None,
    limits: DigestLimits = DigestLimits(),  # noqa: B008
) -> tuple[Digest, Path]:
    now = now or datetime.now(UTC)
    digest = build_digest(
        session,
        provider,
        since=now - timedelta(hours=since_hours),
        day=now.astimezone().date(),
        limits=limits,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{digest.day.isoformat()}.md"
    path.write_text(render_markdown(digest), encoding="utf-8")
    return digest, path


def open_provider(model: str) -> OllamaProvider | None:
    provider = OllamaProvider(model_name=model)
    if provider.is_available():
        return provider
    logger.warning("Ollama model %s is not available; writing digest without AI", model)
    provider.close()
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since-hours", type=int, default=36)
    parser.add_argument("--model", default=settings.summary_model)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--no-ai", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO)

    from database.session import SessionLocal

    with OllamaServer() as server, SessionLocal() as session:
        provider = (
            None if args.no_ai or not server.start() else open_provider(args.model)
        )
        try:
            digest, path = generate_digest(
                session,
                provider,
                since_hours=args.since_hours,
                output_dir=args.output_dir,
            )
        finally:
            if provider is not None:
                provider.close()

    print(f"{path} items={len(digest.items)} ai_failures={digest.ai_failures}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
