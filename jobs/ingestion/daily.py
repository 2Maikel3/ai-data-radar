"""Daily ingestion entry point, meant to be started by launchd.

Runs every configured ingestion task in sequence (one SQLite writer), each in
its own session so one failing source does not block the others. A file lock
prevents two overlapping runs. Exit code is non-zero if any task failed.

Usage:
    python -m jobs.ingestion.daily
    python -m jobs.ingestion.daily --arxiv-max-results 50
"""

from __future__ import annotations

import argparse
import fcntl
import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.services.library_summaries import (
    summarize_library,
    summarize_recent_articles,
)
from ingestion.connectors.github_releases import GithubReleasesClient
from ingestion.pipeline.arxiv_service import ArxivIngestionService
from ingestion.pipeline.feeds_service import (
    ArticleIngestionService,
    fetch_feed_batches,
    fetch_hn_batches,
)
from ingestion.pipeline.fulltext_service import fetch_pending_fulltext
from ingestion.pipeline.github_releases_service import GithubReleasesIngestionService
from ingestion.pipeline.huggingface_service import HuggingFaceIngestionService
from ingestion.sources.feeds_config import DEFAULT_FEEDS_PATH, load_feeds
from ingestion.sources.watchlist import DEFAULT_WATCHLIST_PATH, load_watchlist
from intelligence.entities.tagger import (
    DEFAULT_ENTITIES_PATH,
    load_rules,
    tag_documents,
)
from intelligence.summarization.weekly import build_weekly_markdown
from jobs.reports.weekly_digest import WEEKLY_DIR, due_week
from jobs.status import notify, read_status, write_status

logger = logging.getLogger("jobs.ingestion.daily")

DEFAULT_LOCK_PATH = Path(settings.storage_dir) / "daily_ingestion.lock"

# Subject areas relevant to AI, ML, data science/engineering and software.
ARXIV_DAILY_CATEGORIES = (
    "cs.AI",
    "cs.LG",
    "stat.ML",
    "cs.CL",
    "cs.CV",
    "cs.IR",
    "cs.MA",
    "cs.DB",
    "cs.DC",
    "cs.SE",
)
DEFAULT_ARXIV_MAX_RESULTS = 300


def arxiv_daily_query(categories: tuple[str, ...] = ARXIV_DAILY_CATEGORIES) -> str:
    return " OR ".join(f"cat:{category}" for category in categories)


@dataclass(frozen=True, slots=True)
class TaskOutcome:
    name: str
    status: str
    summary: str


IngestionTask = Callable[[Session], TaskOutcome]


def arxiv_task(max_results: int) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        result = ArxivIngestionService(session).run(
            search_query=arxiv_daily_query(),
            max_results=max_results,
        )
        summary = (
            f"discovered={result.items_discovered} created={result.items_created} "
            f"updated={result.items_updated} skipped={result.items_skipped}"
        )
        if result.error_message:
            summary += f" error={result.error_message}"
        return TaskOutcome(name="arxiv", status=result.status, summary=summary)

    return run


def github_releases_task(watchlist_path: Path) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        repos = load_watchlist(watchlist_path).github
        result = GithubReleasesIngestionService(
            session,
            client_factory=lambda: GithubReleasesClient(
                token=settings.github_token or None
            ),
        ).run(repos)
        summary = (
            f"repos={len(repos)} discovered={result.items_discovered} "
            f"created={result.items_created} updated={result.items_updated} "
            f"skipped={result.items_skipped}"
        )
        if result.error_message:
            summary += f" error={result.error_message}"
        return TaskOutcome(
            name="github_releases", status=result.status, summary=summary
        )

    return run


def feeds_task(feeds_path: Path) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        config = load_feeds(feeds_path)
        batches, errors = fetch_feed_batches(config.feeds)
        result = ArticleIngestionService(
            session,
            source_name="Blogs & newsletters",
            connector_type="feeds",
            base_url=None,
        ).run(batches, errors)
        return TaskOutcome("feeds", result.status, _article_summary(result))

    return run


def hacker_news_task(feeds_path: Path) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        config = load_feeds(feeds_path)
        batches, errors = fetch_hn_batches(config.hacker_news)
        result = ArticleIngestionService(
            session,
            source_name="Hacker News",
            connector_type="hacker_news",
            base_url="https://news.ycombinator.com",
        ).run(batches, errors)
        return TaskOutcome("hacker_news", result.status, _article_summary(result))

    return run


def _article_summary(result) -> str:
    summary = (
        f"discovered={result.items_discovered} created={result.items_created} "
        f"updated={result.items_updated} skipped={result.items_skipped}"
    )
    if result.error_message:
        summary += f" error={result.error_message}"
    return summary


def fulltext_task() -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        stats = fetch_pending_fulltext(session)
        return TaskOutcome(
            "fulltext",
            "completed",
            f"pending={stats.pending} fetched={stats.fetched} failed={stats.failed}",
        )

    return run


def source_health_task() -> IngestionTask:
    """Reports feeds that fail, stay empty or went quiet (never fails the job)."""

    def run(session: Session) -> TaskOutcome:
        from backend.app.services.source_health import feed_health

        names = [f.name for f in load_feeds(DEFAULT_FEEDS_PATH).feeds]
        bad = [h for h in feed_health(session, names) if h.status != "ok"]
        listing = "; ".join(f"{h.name} ({h.status})" for h in bad)
        return TaskOutcome(
            "source_health", "completed", f"flagged={len(bad)} {listing}"[:500]
        )

    return run


def email_alerts_task() -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        from jobs.notify.email_alerts import run as send_alerts

        return TaskOutcome("email_alerts", "completed", send_alerts(session))

    return run


def cloud_sync_task() -> IngestionTask:
    """Last step: mirror new data to Supabase when SUPABASE_DB_URL is set."""

    def run(session: Session) -> TaskOutcome:
        if not settings.supabase_db_url:
            return TaskOutcome(
                "cloud_sync", "completed", "skipped: SUPABASE_DB_URL not set"
            )
        from sqlalchemy.exc import OperationalError

        from jobs.sync.supabase_sync import cloud_engine, sync_all

        engine = cloud_engine(settings.supabase_db_url)
        try:
            stats = sync_all(session, engine)
        except OperationalError as exc:
            # A dropped connection (pooler restart, network blip, laptop
            # sleep) leaves the pool with dead sockets. The sync is
            # idempotent, so start over once on fresh connections.
            logger.warning("cloud_sync connection lost, retrying once: %s", exc.orig)
            engine.dispose()
            session.rollback()
            stats = sync_all(session, engine)
        finally:
            engine.dispose()
        return TaskOutcome("cloud_sync", "completed", f"rows_sent={stats.total}")

    return run


def entities_task(path: Path) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        rules = load_rules(path)
        with session.begin():
            stats = tag_documents(session, rules)
        return TaskOutcome(
            "entities",
            "completed",
            f"entities={len(rules)} documents={stats.documents} new_links={stats.new_links}",
        )

    return run


def weekly_digest_task() -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        week = due_week(datetime.now().astimezone().date())
        if week is None:
            return TaskOutcome("weekly_digest", "completed", "not a report day")
        path = WEEKLY_DIR / f"{week}.md"
        if path.exists():
            return TaskOutcome(
                "weekly_digest", "completed", f"{path.name} already written"
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        markdown = build_weekly_markdown(session)
        path.write_text(markdown, encoding="utf-8")
        note = f"wrote {path.name}"
        if settings.weekly_email:
            from jobs.notify.email_alerts import is_configured, send_weekly

            if is_configured():
                send_weekly(markdown)
                note += " emailed"
        return TaskOutcome("weekly_digest", "completed", note)

    return run


def huggingface_task(limit: int) -> IngestionTask:
    def run(session: Session) -> TaskOutcome:
        result = HuggingFaceIngestionService(session).run(limit=limit)
        summary = (
            f"discovered={result.items_discovered} created={result.items_created} "
            f"updated={result.items_updated} skipped={result.items_skipped}"
        )
        if result.error_message:
            summary += f" error={result.error_message}"
        return TaskOutcome(name="huggingface", status=result.status, summary=summary)

    return run


def digest_task(model: str) -> IngestionTask:
    """Runs last. Works without AI, so a missing model never fails the job."""

    def run(session: Session) -> TaskOutcome:
        from intelligence.providers.ollama import OllamaServer
        from jobs.reports.daily_digest import generate_digest, open_provider

        # Ollama only runs while the digest is being generated.
        with OllamaServer() as server:
            provider = open_provider(model) if server.start() else None
            library_note = "off"
            try:
                digest, path = generate_digest(session, provider)
                if provider is not None:
                    stats = summarize_library(session, provider)
                    library_note = f"{stats.summarized}/{stats.pending}" + (
                        f" failed={stats.failed}" if stats.failed else ""
                    )
                    recent = summarize_recent_articles(session, provider)
                    library_note += f" articles={recent.summarized}/{recent.pending}"
            finally:
                if provider is not None:
                    provider.close()
        summary = (
            f"items={len(digest.items)} ai={digest.ai_model or 'off'} "
            f"ai_failures={digest.ai_failures} library_summaries={library_note} "
            f"file={path}"
        )
        return TaskOutcome(name="digest", status="completed", summary=summary)

    return run


def backup_task(keep: int) -> IngestionTask:
    """Runs first: a consistent copy of the database before anything changes."""

    def run(session: Session) -> TaskOutcome:
        from jobs.maintenance.backup_database import backup_database, sqlite_path

        result = backup_database(
            sqlite_path(settings.database_url),
            Path(settings.storage_dir) / "backups",
            keep=keep,
        )
        return TaskOutcome(
            "backup",
            "completed",
            f"file={result.path.name} bytes={result.size_bytes} pruned={result.pruned}",
        )

    return run


def embeddings_task(model: str) -> IngestionTask:
    """Vectorize new or changed documents. Skipped (not failed) without Ollama."""

    def run(session: Session) -> TaskOutcome:
        from intelligence.embeddings.service import embed_missing
        from intelligence.providers.base import LLMProviderError
        from intelligence.providers.ollama import OllamaProvider, OllamaServer

        with OllamaServer() as server:
            if not server.start():
                return TaskOutcome(
                    "embeddings", "completed", "skipped: Ollama unavailable"
                )
            try:
                with OllamaProvider(model_name=model) as client:
                    stats = embed_missing(session, client, model)
            except LLMProviderError as exc:
                return TaskOutcome("embeddings", "completed", f"skipped: {exc}")
        return TaskOutcome(
            "embeddings", "completed", f"model={model} embedded={stats.embedded}"
        )

    return run


def run_tasks(
    tasks: list[tuple[str, IngestionTask]],
    session_factory: Callable[[], Session],
) -> list[TaskOutcome]:
    outcomes: list[TaskOutcome] = []
    for name, task in tasks:
        try:
            with session_factory() as session:
                outcome = task(session)
        except Exception as exc:
            logger.exception("Task %s crashed", name)
            outcome = TaskOutcome(name=name, status="failed", summary=str(exc))
        logger.info("%s: %s %s", outcome.name, outcome.status, outcome.summary)
        outcomes.append(outcome)
    return outcomes


@contextmanager
def keep_awake() -> Iterator[None]:
    """Hold a macOS idle-sleep assertion for the duration of the run.

    launchd fires a missed StartCalendarInterval on the next wake, which on a
    laptop is often a few-second "dark wake": without an assertion the Mac
    goes back to sleep mid-request and the open connections die (arXiv read
    timeout, Supabase "server closed the connection"). No-op off macOS.
    """
    caffeinate = shutil.which("caffeinate") if sys.platform == "darwin" else None
    process = None
    if caffeinate:
        try:
            process = subprocess.Popen([caffeinate, "-i", "-w", str(os.getpid())])
        except OSError as exc:
            logger.warning("caffeinate unavailable: %s", exc)
    try:
        yield
    finally:
        if process is not None:
            process.terminate()
            process.wait(timeout=5)


@contextmanager
def single_instance_lock(path: Path) -> Iterator[bool]:
    """Yield True if the lock was acquired, False if another run holds it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def ran_today(storage_dir: Path, now: datetime | None = None) -> bool:
    """True if a run already finished today (local calendar day)."""
    finished = read_status(storage_dir).finished_at
    if finished is None:
        return False
    today = (now or datetime.now()).astimezone().date()
    return finished.astimezone().date() == today


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--arxiv-max-results", type=int, default=DEFAULT_ARXIV_MAX_RESULTS
    )
    parser.add_argument("--lock-path", type=Path, default=DEFAULT_LOCK_PATH)
    parser.add_argument("--watchlist", type=Path, default=DEFAULT_WATCHLIST_PATH)
    parser.add_argument("--feeds", type=Path, default=DEFAULT_FEEDS_PATH)
    parser.add_argument("--entities", type=Path, default=DEFAULT_ENTITIES_PATH)
    parser.add_argument("--huggingface-limit", type=int, default=30)
    parser.add_argument("--digest-model", default=settings.summary_model)
    parser.add_argument("--embedding-model", default=settings.embedding_model)
    parser.add_argument("--no-embeddings", action="store_true")
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--backup-keep", type=int, default=14)
    parser.add_argument("--no-digest", action="store_true")
    parser.add_argument(
        "--force",
        action="store_true",
        help="run even if today's run already finished",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    from database.session import SessionLocal

    tasks: list[tuple[str, IngestionTask]] = []
    if not args.no_backup:
        tasks.append(("backup", backup_task(args.backup_keep)))
    tasks += [
        ("arxiv", arxiv_task(args.arxiv_max_results)),
        ("github_releases", github_releases_task(args.watchlist)),
        ("huggingface", huggingface_task(args.huggingface_limit)),
        ("feeds", feeds_task(args.feeds)),
        ("hacker_news", hacker_news_task(args.feeds)),
        ("entities", entities_task(args.entities)),
        ("fulltext", fulltext_task()),
    ]
    if not args.no_embeddings:
        tasks.append(("embeddings", embeddings_task(args.embedding_model)))
    if not args.no_digest:
        tasks.append(("digest", digest_task(args.digest_model)))
        tasks.append(("weekly_digest", weekly_digest_task()))
    tasks.append(("source_health", source_health_task()))
    tasks.append(("email_alerts", email_alerts_task()))
    tasks.append(("cloud_sync", cloud_sync_task()))

    with keep_awake(), single_instance_lock(args.lock_path) as acquired:
        if not acquired:
            logger.warning("Another daily ingestion is running; exiting")
            return 0
        # launchd starts the job at login/boot and at the scheduled time (or
        # on the first wake after it): whichever comes first does the day's run.
        if not args.force and ran_today(Path(settings.storage_dir)):
            logger.info("Daily ingestion already ran today; exiting")
            return 0
        outcomes = run_tasks(tasks, SessionLocal)
        write_status(Path(settings.storage_dir), outcomes)
        failed = [o.name for o in outcomes if o.status == "failed"]
        if failed:
            notify("AI & Data Radar", f"El job diario falló en: {', '.join(failed)}")
        for outcome in outcomes:
            if outcome.name == "weekly_digest" and outcome.summary.startswith("wrote"):
                notify("AI & Data Radar", "Tu resumen semanal está listo")

    return 0 if all(outcome.status == "completed" for outcome in outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
