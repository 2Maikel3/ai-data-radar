"""Load the user-editable feed list (``config/feeds.toml``)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from ingestion.sources.watchlist import WatchlistError, _validate_categories

DEFAULT_FEEDS_PATH = Path("config/feeds.toml")


@dataclass(frozen=True, slots=True)
class FeedSpec:
    name: str
    url: str
    categories: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HackerNewsQuery:
    query: str
    min_points: int
    categories: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FeedsConfig:
    feeds: tuple[FeedSpec, ...]
    hacker_news: tuple[HackerNewsQuery, ...]


def parse_feeds(data: dict) -> FeedsConfig:
    feeds: list[FeedSpec] = []
    seen: set[str] = set()
    for index, entry in enumerate(data.get("feed", [])):
        where = f"feed[{index}]"
        if not isinstance(entry, dict) or not all(
            isinstance(entry.get(k), str) for k in ("name", "url")
        ):
            raise WatchlistError(f"{where}: 'name' and 'url' are required")
        if urlsplit(entry["url"]).scheme not in {"http", "https"}:
            raise WatchlistError(f"{where}: url must be http(s)")
        if entry["url"] in seen:
            raise WatchlistError(f"{where}: duplicate url {entry['url']}")
        seen.add(entry["url"])
        feeds.append(
            FeedSpec(
                entry["name"],
                entry["url"],
                _validate_categories(entry.get("categories", []), where),
            )
        )

    queries: list[HackerNewsQuery] = []
    for index, entry in enumerate(data.get("hacker_news", [])):
        where = f"hacker_news[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("query"), str):
            raise WatchlistError(f"{where}: 'query' is required")
        points = entry.get("min_points", 100)
        if not isinstance(points, int) or points < 1:
            raise WatchlistError(f"{where}: min_points must be a positive integer")
        queries.append(
            HackerNewsQuery(
                entry["query"],
                points,
                _validate_categories(entry.get("categories", []), where),
            )
        )
    return FeedsConfig(tuple(feeds), tuple(queries))


def load_feeds(path: Path = DEFAULT_FEEDS_PATH) -> FeedsConfig:
    with path.open("rb") as handle:
        return parse_feeds(tomllib.load(handle))
