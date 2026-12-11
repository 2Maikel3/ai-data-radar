"""Load the user-editable watch list (``config/watchlist.toml``)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from intelligence.classification.taxonomy import taxonomy_by_slug

DEFAULT_WATCHLIST_PATH = Path("config/watchlist.toml")

_REPO_RE = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")


class WatchlistError(ValueError):
    """Raised when the watch list is malformed."""


@dataclass(frozen=True, slots=True)
class WatchedGithubRepo:
    repo: str  # normalized "owner/name", lowercase
    categories: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Watchlist:
    github: tuple[WatchedGithubRepo, ...]


def normalize_repo(value: str) -> str:
    repo = value.strip().removesuffix(".git").strip("/")
    if not _REPO_RE.fullmatch(repo):
        raise WatchlistError(f"Invalid GitHub repository: {value!r}")
    return repo.lower()


def _validate_categories(values: object, where: str) -> tuple[str, ...]:
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise WatchlistError(f"{where}: categories must be a list of strings")
    known = taxonomy_by_slug()
    unknown = [slug for slug in values if slug not in known]
    if unknown:
        raise WatchlistError(f"{where}: unknown categories {unknown}")
    return tuple(dict.fromkeys(values))


def parse_watchlist(data: dict) -> Watchlist:
    github: list[WatchedGithubRepo] = []
    seen: set[str] = set()
    for index, entry in enumerate(data.get("github", [])):
        where = f"github[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("repo"), str):
            raise WatchlistError(f"{where}: missing 'repo'")
        repo = normalize_repo(entry["repo"])
        if repo in seen:
            raise WatchlistError(f"{where}: duplicate repository {repo}")
        seen.add(repo)
        categories = _validate_categories(entry.get("categories", []), where)
        github.append(WatchedGithubRepo(repo=repo, categories=categories))
    return Watchlist(github=tuple(github))


def load_watchlist(path: Path = DEFAULT_WATCHLIST_PATH) -> Watchlist:
    with path.open("rb") as handle:
        return parse_watchlist(tomllib.load(handle))
