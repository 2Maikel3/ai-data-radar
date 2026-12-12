"""Alerts: user-defined keywords and authors matched against documents (no AI)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_ALERTS_PATH = Path("config/alerts.toml")
MAX_TEXT_CHARS = 3000
_AUTHOR_KEYS = ("authors", "author", "author_login")


class AlertsConfigError(ValueError):
    """Raised when the alerts file is malformed."""


@dataclass(frozen=True, slots=True)
class Alert:
    name: str
    keywords: re.Pattern[str] | None
    authors: tuple[str, ...]  # lowercase

    def matches(self, title: str, abstract: str | None, authors: list[str]) -> bool:
        if self.keywords and (
            self.keywords.search(title)
            or self.keywords.search((abstract or "")[:MAX_TEXT_CHARS])
        ):
            return True
        names = [a.lower() for a in authors]
        return any(wanted in name for wanted in self.authors for name in names)


def document_authors(raw_metadata: dict[str, Any] | None) -> list[str]:
    found: list[str] = []
    for key in _AUTHOR_KEYS:
        value = (raw_metadata or {}).get(key)
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, list):
            found.extend(v for v in value if isinstance(v, str))
    return found


def parse_alerts(data: dict) -> list[Alert]:
    alerts: list[Alert] = []
    seen: set[str] = set()
    for index, entry in enumerate(data.get("alert", [])):
        where = f"alert[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise AlertsConfigError(f"{where}: 'name' is required")
        name = entry["name"].strip()
        if name in seen:
            raise AlertsConfigError(f"{where}: duplicate alert {name}")
        seen.add(name)
        lists = {}
        for key in ("keywords", "authors"):
            values = entry.get(key, [])
            if not isinstance(values, list) or not all(
                isinstance(v, str) and v.strip() for v in values
            ):
                raise AlertsConfigError(
                    f"{where}: {key} must be a list of non-empty strings"
                )
            lists[key] = [v.strip() for v in values]
        if not lists["keywords"] and not lists["authors"]:
            raise AlertsConfigError(f"{where}: needs keywords or authors")
        pattern = None
        if lists["keywords"]:
            body = "|".join(
                re.escape(k) for k in sorted(lists["keywords"], key=len, reverse=True)
            )
            pattern = re.compile(rf"(?<![\w-])(?:{body})(?![\w-])", re.IGNORECASE)
        alerts.append(Alert(name, pattern, tuple(a.lower() for a in lists["authors"])))
    return alerts


def load_alerts(path: Path = DEFAULT_ALERTS_PATH) -> list[Alert]:
    if not path.exists():
        return []
    with path.open("rb") as handle:
        return parse_alerts(tomllib.load(handle))
