"""Client for the public Hugging Face Hub API (model listings).

No token required for public listings.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

import httpx

DEFAULT_API_URL = "https://huggingface.co/api"
MAX_LIMIT = 100


class HuggingFaceAPIError(RuntimeError):
    """Raised when a Hugging Face API request or response is invalid."""


@dataclass(frozen=True, slots=True)
class HuggingFaceModel:
    """Normalized metadata for one Hub model.

    ``stable_metadata`` excludes popularity counters, which change daily and
    belong to the source observation, not to the canonical document.
    """

    model_id: str
    author: str | None
    pipeline_tag: str | None
    library_name: str | None
    tags: tuple[str, ...]
    created_at: datetime | None
    last_modified: datetime | None
    likes: int | None
    downloads: int | None
    trending_score: int | None

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.model_id}"

    def stable_metadata(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "author": self.author,
            "pipeline_tag": self.pipeline_tag,
            "library_name": self.library_name,
            "tags": list(self.tags),
            "created_at": _iso(self.created_at),
        }

    def observation_metadata(self) -> dict[str, Any]:
        return {
            **self.stable_metadata(),
            "last_modified": _iso(self.last_modified),
            "likes": self.likes,
            "downloads": self.downloads,
            "trending_score": self.trending_score,
        }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_datetime(value: object, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise HuggingFaceAPIError(f"Invalid {field}: {value!r}")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise HuggingFaceAPIError(f"Invalid {field}: {value!r}") from exc


def _optional_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_model(payload: dict[str, Any]) -> HuggingFaceModel:
    model_id = payload.get("id") or payload.get("modelId")
    if not isinstance(model_id, str) or not model_id.strip():
        raise HuggingFaceAPIError("Hugging Face model payload is missing its id")
    model_id = model_id.strip()

    author = payload.get("author")
    if not isinstance(author, str):
        author = model_id.split("/", 1)[0] if "/" in model_id else None

    tags = payload.get("tags") or []
    return HuggingFaceModel(
        model_id=model_id,
        author=author,
        pipeline_tag=payload.get("pipeline_tag") or None,
        library_name=payload.get("library_name") or None,
        tags=tuple(tag for tag in tags if isinstance(tag, str)),
        created_at=_parse_datetime(payload.get("createdAt"), "createdAt"),
        last_modified=_parse_datetime(payload.get("lastModified"), "lastModified"),
        likes=_optional_int(payload.get("likes")),
        downloads=_optional_int(payload.get("downloads")),
        trending_score=_optional_int(payload.get("trendingScore")),
    )


class HuggingFaceClient:
    def __init__(
        self,
        *,
        api_url: str = DEFAULT_API_URL,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": "AI-Data-Radar/0.1"},
            follow_redirects=True,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def trending_models(self, *, limit: int = 30) -> list[HuggingFaceModel]:
        if not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")

        try:
            response = self._client.get(
                f"{self.api_url}/models",
                params={"sort": "trendingScore", "limit": limit},
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            raise HuggingFaceAPIError(f"Hugging Face request failed: {exc}") from exc
        except ValueError as exc:
            raise HuggingFaceAPIError("Invalid JSON from Hugging Face") from exc

        if not isinstance(payload, list):
            raise HuggingFaceAPIError("Unexpected Hugging Face response")
        return [parse_model(item) for item in payload if isinstance(item, dict)]
