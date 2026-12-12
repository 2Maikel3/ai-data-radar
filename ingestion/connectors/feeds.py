"""Connectors for blog/newsletter feeds (RSS 2.0 and Atom) and Hacker News.

Feed content is untrusted: it is reduced to plain text, length-capped, and
links are normalised (no tracking parameters, no fragments) so the same
article is recognised whichever source reports it.
"""

from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Self
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree

import httpx

USER_AGENT = "AI-Data-Radar/0.1"
MAX_SUMMARY_CHARS = 4000
HN_API = "https://hn.algolia.com/api/v1"

_ATOM = "{http://www.w3.org/2005/Atom}"
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_TRACKING = re.compile(
    r"^(utm_|fbclid$|gclid$|mc_|ref$|ref_src$|source$)", re.IGNORECASE
)


class FeedError(RuntimeError):
    """Raised when a feed or API response cannot be fetched or parsed."""


@dataclass(frozen=True, slots=True)
class FeedItem:
    url: str  # normalised, used as the document identifier
    title: str
    summary: str | None
    published_at: datetime | None
    author: str | None
    feed: str  # name of the feed or query it came from
    extra: dict[str, Any] = field(default_factory=dict)  # volatile counters

    def stable_metadata(self) -> dict[str, Any]:
        return {"feed": self.feed, "author": self.author}

    def observation_metadata(self) -> dict[str, Any]:
        return {**self.stable_metadata(), **self.extra}


def normalize_url(value: str) -> str:
    parts = urlsplit(value.strip())
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if not _TRACKING.match(k)]
    )
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, query, ""))


class _TextExtractor(HTMLParser):
    _BLOCK = frozenset({"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"})
    _SKIP = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self._SKIP:
            self._skip += 1
        elif tag in self._BLOCK:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str | None) -> str | None:
    if not value:
        return None
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = " ".join(html.unescape("".join(parser.parts)).split())
    return text[:MAX_SUMMARY_CHARS] or None


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
    return (
        parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    )


def _text(element: ElementTree.Element, *paths: str) -> str | None:
    for path in paths:
        child = element.find(path)
        if child is not None and child.text and child.text.strip():
            return child.text.strip()
    return None


def parse_feed(xml_content: bytes | str, feed_name: str) -> list[FeedItem]:
    """Parse an RSS 2.0 or Atom document into items (entries without a link are skipped)."""
    try:
        root = ElementTree.fromstring(xml_content)
    except ElementTree.ParseError as exc:
        raise FeedError(f"Invalid feed XML for {feed_name}: {exc}") from exc

    items: list[FeedItem] = []
    if root.tag == f"{_ATOM}feed":
        for entry in root.findall(f"{_ATOM}entry"):
            link = None
            for candidate in entry.findall(f"{_ATOM}link"):
                if candidate.get("rel", "alternate") == "alternate" and candidate.get(
                    "href"
                ):
                    link = candidate.get("href")
                    break
            title = _text(entry, f"{_ATOM}title")
            if not link or not title:
                continue
            body = _text(entry, f"{_ATOM}summary", f"{_ATOM}content")
            author = entry.find(f"{_ATOM}author/{_ATOM}name")
            items.append(
                FeedItem(
                    url=normalize_url(link),
                    title=html_to_text(title) or title,
                    summary=html_to_text(body),
                    published_at=_parse_date(
                        _text(entry, f"{_ATOM}published", f"{_ATOM}updated")
                    ),
                    author=author.text.strip()
                    if author is not None and author.text
                    else None,
                    feed=feed_name,
                )
            )
    elif root.tag == "rss" or root.find("channel") is not None:
        for item in root.iter("item"):
            link = _text(item, "link")
            title = _text(item, "title")
            if not link or not title:
                continue
            body = _text(item, "description", f"{_CONTENT}encoded")
            items.append(
                FeedItem(
                    url=normalize_url(link),
                    title=html_to_text(title) or title,
                    summary=html_to_text(body),
                    published_at=_parse_date(_text(item, "pubDate", f"{_DC}date")),
                    author=_text(item, f"{_DC}creator", "author"),
                    feed=feed_name,
                )
            )
    else:
        raise FeedError(f"Unrecognised feed format for {feed_name}")
    return items


class _HttpClient:
    def __init__(self, timeout: float, http_client: httpx.Client | None) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def _get(self, url: str, **kwargs: Any) -> httpx.Response:
        try:
            response = self._client.get(url, **kwargs)
        except httpx.HTTPError as exc:
            raise FeedError(f"Request failed for {url}: {exc}") from exc
        if response.is_error:
            raise FeedError(f"HTTP {response.status_code} for {url}")
        return response


class FeedClient(_HttpClient):
    def __init__(
        self, *, timeout: float = 30.0, http_client: httpx.Client | None = None
    ) -> None:
        super().__init__(timeout, http_client)

    def fetch(self, name: str, url: str, *, limit: int = 15) -> list[FeedItem]:
        items = parse_feed(self._get(url).content, name)
        return items[:limit]


class HackerNewsClient(_HttpClient):
    """Stories above a score threshold, via the public Algolia HN search API."""

    def __init__(
        self, *, timeout: float = 30.0, http_client: httpx.Client | None = None
    ) -> None:
        super().__init__(timeout, http_client)

    def search(
        self, query: str, *, min_points: int = 100, days: int = 7, limit: int = 20
    ) -> list[FeedItem]:
        since = int(time.time()) - days * 86400
        payload = self._get(
            f"{HN_API}/search_by_date",
            params={
                "tags": "story",
                "query": query,
                "numericFilters": f"points>={min_points},created_at_i>={since}",
                "hitsPerPage": limit,
            },
        )
        try:
            hits = payload.json()["hits"]
        except (ValueError, KeyError, TypeError) as exc:
            raise FeedError("Unexpected Hacker News response") from exc

        items: list[FeedItem] = []
        for hit in hits:
            if (
                not isinstance(hit, dict)
                or not hit.get("title")
                or not hit.get("objectID")
            ):
                continue
            url = (
                hit.get("url")
                or f"https://news.ycombinator.com/item?id={hit['objectID']}"
            )
            items.append(
                FeedItem(
                    url=normalize_url(url),
                    title=str(hit["title"]),
                    summary=html_to_text(hit.get("story_text")),
                    published_at=_parse_date(hit.get("created_at")),
                    author=hit.get("author"),
                    feed=f"Hacker News: {query}",
                    extra={
                        "hn_id": hit["objectID"],
                        "hn_points": hit.get("points"),
                        "hn_comments": hit.get("num_comments"),
                    },
                )
            )
        return items
