"""Write the weekly digest to ``<storage>/digests/weekly/YYYY-Www.md``.

    python -m jobs.reports.weekly_digest [--days 7]

Also used by the daily job, which calls :func:`due_week` to write it once per
week (on Sunday, or on Monday if Sunday's run was missed).
"""

from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path

from backend.app.core.config import settings
from intelligence.summarization.weekly import build_weekly_markdown

WEEKLY_DIR = Path(settings.storage_dir) / "digests" / "weekly"


def due_week(today: date) -> str | None:
    """ISO week id (``2026-W50``) to report on ``today``, or None if not a report day."""
    if today.weekday() == 6:  # Sunday: the week that is ending
        year, week, _ = today.isocalendar()
    elif today.weekday() == 0:  # Monday: the week that just ended
        year, week, _ = date.fromordinal(today.toordinal() - 1).isocalendar()
    else:
        return None
    return f"{year}-W{week:02d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--output-dir", type=Path, default=WEEKLY_DIR)
    args = parser.parse_args(argv)

    from database.session import SessionLocal

    year, week, _ = datetime.now().astimezone().isocalendar()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / f"{year}-W{week:02d}.md"
    with SessionLocal() as session:
        path.write_text(
            build_weekly_markdown(session, days=args.days), encoding="utf-8"
        )
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
