"""Last daily-run status (a small JSON file) and best-effort macOS notifications."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

STATUS_FILE = "job_status.json"
STALE_AFTER = timedelta(hours=36)


@dataclass(frozen=True, slots=True)
class JobStatus:
    finished_at: datetime | None
    tasks: list[dict[str, str]]

    @property
    def failed(self) -> list[str]:
        return [t["name"] for t in self.tasks if t.get("status") == "failed"]

    def is_stale(self, now: datetime | None = None) -> bool:
        if self.finished_at is None:
            return True
        return (now or datetime.now(UTC)) - self.finished_at > STALE_AFTER


def write_status(
    storage_dir: Path, outcomes: list, now: datetime | None = None
) -> Path:
    path = storage_dir / STATUS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "finished_at": (now or datetime.now(UTC)).isoformat(),
        "tasks": [
            {"name": o.name, "status": o.status, "summary": o.summary[:500]}
            for o in outcomes
        ],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def read_status(storage_dir: Path) -> JobStatus:
    path = storage_dir / STATUS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        finished = datetime.fromisoformat(data["finished_at"])
        tasks = [t for t in data["tasks"] if isinstance(t, dict)]
    except (OSError, ValueError, KeyError, TypeError):
        return JobStatus(None, [])
    return JobStatus(finished, tasks)


def notify(title: str, message: str) -> None:
    """Show a macOS notification; silently do nothing elsewhere or on error."""
    if sys.platform != "darwin":
        return
    script = "display notification (item 1 of argv) with title (item 2 of argv)"
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                f"on run argv\n{script}\nend run",
                message[:200],
                title[:80],
            ],
            check=False,
            timeout=10,
            capture_output=True,
        )
    except (OSError, subprocess.SubprocessError):
        pass
