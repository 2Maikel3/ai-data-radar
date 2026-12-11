"""Client for the official GitHub REST API (repository releases).

Works unauthenticated (60 requests/hour), which covers a small daily watch
list. A token can be passed later to raise the limit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Self

import httpx

DEFAULT_API_URL = "https://api.github.com"
MAX_PER_PAGE = 100


class GithubAPIError(RuntimeError):
    """Raised when a GitHub API request or response is invalid."""


@dataclass(frozen=True, slots=True)
class GithubRelease:
    """Normalized metadata for one GitHub release."""

    repo: str  # "owner/name", lowercase
    release_id: int
    tag_name: str
    name: str | None
    body: str | None
    html_url: str
    prerelease: bool
    published_at: datetime | None
    created_at: datetime | None
    author_login: str | None

    @property
    def identifier(self) -> str:
        """Stable identity: tags are unique within a repository."""
        return f"{self.repo}@{self.tag_name}"

    @property
    def title(self) -> str:
        label = (self.name or "").strip()
        if not label or self.tag_name.lstrip("vV") in label:
            return f"{self.repo} {label or self.tag_name}"
        return f"{self.repo} {self.tag_name}: {label}"

    def to_metadata(self) -> dict[str, Any]:
        data = asdict(self)
        for field in ("published_at", "created_at"):
            value = data[field]
            data[field] = value.isoformat() if value is not None else None
        return data


def _parse_datetime(value: object, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise GithubAPIError(f"Invalid {field}: {value!r}")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise GithubAPIError(f"Invalid {field}: {value!r}") from exc


def parse_release(repo: str, payload: dict[str, Any]) -> GithubRelease:
    try:
        release_id = payload["id"]
        tag_name = payload["tag_name"]
        html_url = payload["html_url"]
    except (KeyError, TypeError) as exc:
        raise GithubAPIError(f"Malformed release payload for {repo}") from exc

    if not isinstance(release_id, int) or not tag_name or not html_url:
        raise GithubAPIError(f"Malformed release payload for {repo}")

    author = payload.get("author") or {}
    return GithubRelease(
        repo=repo,
        release_id=release_id,
        tag_name=str(tag_name),
        name=payload.get("name") or None,
        body=payload.get("body") or None,
        html_url=str(html_url),
        prerelease=bool(payload.get("prerelease", False)),
        published_at=_parse_datetime(payload.get("published_at"), "published_at"),
        created_at=_parse_datetime(payload.get("created_at"), "created_at"),
        author_login=author.get("login") if isinstance(author, dict) else None,
    )


class GithubReleasesClient:
    """Synchronous client for ``GET /repos/{owner}/{repo}/releases``."""

    def __init__(
        self,
        *,
        api_url: str = DEFAULT_API_URL,
        timeout: float = 30.0,
        token: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "AI-Data-Radar/0.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self.api_url = api_url.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout, headers=headers, follow_redirects=True
        )
        if http_client is not None:
            self._client.headers.update(headers)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def list_releases(self, repo: str, *, per_page: int = 10) -> list[GithubRelease]:
        """Return the most recent published releases (newest first)."""
        if not 1 <= per_page <= MAX_PER_PAGE:
            raise ValueError(f"per_page must be between 1 and {MAX_PER_PAGE}")

        url = f"{self.api_url}/repos/{repo}/releases"
        try:
            response = self._client.get(url, params={"per_page": per_page})
        except httpx.HTTPError as exc:
            raise GithubAPIError(f"GitHub request failed for {repo}: {exc}") from exc

        if response.status_code in (403, 429) and (
            response.headers.get("x-ratelimit-remaining") == "0"
            or response.status_code == 429
        ):
            reset = response.headers.get("x-ratelimit-reset", "unknown")
            raise GithubAPIError(f"GitHub rate limit exceeded (reset at {reset})")
        if response.status_code == 404:
            raise GithubAPIError(f"GitHub repository not found: {repo}")
        if response.is_error:
            raise GithubAPIError(
                f"GitHub request failed for {repo}: HTTP {response.status_code}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise GithubAPIError(f"Invalid JSON from GitHub for {repo}") from exc
        if not isinstance(payload, list):
            raise GithubAPIError(f"Unexpected GitHub response for {repo}")

        return [
            parse_release(repo, item)
            for item in payload
            if isinstance(item, dict) and not item.get("draft", False)
        ]
