from __future__ import annotations

import logging
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Self
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx

ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"
OPENSEARCH_NS = "http://a9.com/-/spec/opensearch/1.1/"
NS = {"atom": ATOM_NS, "arxiv": ARXIV_NS, "opensearch": OPENSEARCH_NS}

logger = logging.getLogger(__name__)

DEFAULT_API_URL = "https://export.arxiv.org/api/query"
MAX_PAGE_SIZE = 2000
MAX_RESULTS = 30000


ARXIV_URL_PATH_PREFIXES = ("/abs/", "/pdf/")

# Modern scheme (April 2007 onwards): YYMM.NNNN (until 2014) or YYMM.NNNNN.
_MODERN_ID_RE = re.compile(r"(?P<base>\d{4}\.\d{4,5})(?:v(?P<version>\d+))?")
# Classic scheme (before April 2007): archive[.SUBJECT-CLASS]/YYMMNNN,
# e.g. hep-th/9901001 or math.GT/0309136. The subject class is not part of
# the canonical identifier.
_CLASSIC_ID_RE = re.compile(
    r"(?P<archive>[A-Za-z]+(?:-[A-Za-z]+)*)"
    r"(?:\.[A-Za-z]+(?:-[A-Za-z]+)*)?"
    r"/(?P<number>\d{7})(?:v(?P<version>\d+))?"
)


class ArxivAPIError(RuntimeError):
    """Raised when an arXiv API request or response is invalid."""


@dataclass(frozen=True, slots=True)
class ArxivIdentifier:
    """A normalized arXiv identifier.

    ``base_id`` is the version-less canonical identity of the paper (for
    example ``2501.01234`` or ``hep-th/9901001``). ``version`` is the
    explicit version suffix (``v2``) or ``None`` when the input had none.
    ``raw`` is the unmodified input, kept for provenance.
    """

    base_id: str
    version: str | None
    raw: str


def normalize_arxiv_identifier(value: str) -> ArxivIdentifier:
    """Normalize a bare arXiv id, an ``arXiv:`` id, or an abs/pdf URL.

    Raises ``ArxivAPIError`` when the value is not a recognizable arXiv
    identifier, instead of guessing.
    """
    raw = value
    candidate = value.strip()

    if "://" in candidate:
        path = urlparse(candidate).path
        for prefix in ARXIV_URL_PATH_PREFIXES:
            if path.startswith(prefix):
                candidate = path[len(prefix) :]
                break
        else:
            raise ArxivAPIError(f"Invalid arXiv identifier: {raw}")
        candidate = candidate.rstrip("/").removesuffix(".pdf")
    elif candidate[:6].lower() == "arxiv:":
        candidate = candidate[6:]

    if match := _MODERN_ID_RE.fullmatch(candidate):
        base_id = match.group("base")
    elif match := _CLASSIC_ID_RE.fullmatch(candidate):
        base_id = f"{match.group('archive').lower()}/{match.group('number')}"
    else:
        raise ArxivAPIError(f"Invalid arXiv identifier: {raw}")

    version_number = match.group("version")
    version = f"v{int(version_number)}" if version_number is not None else None
    if version == "v0":
        raise ArxivAPIError(f"Invalid arXiv identifier version: {raw}")

    return ArxivIdentifier(base_id=base_id, version=version, raw=raw)


@dataclass(frozen=True, slots=True)
class ArxivRecord:
    """Normalized metadata for one arXiv paper."""

    arxiv_id: str
    version: str | None
    title: str
    abstract: str
    abs_url: str
    pdf_url: str | None
    published_at: datetime
    updated_at: datetime
    authors: tuple[str, ...]
    categories: tuple[str, ...]
    primary_category: str | None
    doi: str | None
    journal_reference: str | None
    comment: str | None
    raw_identifier: str | None = None

    def to_metadata(self) -> dict[str, Any]:
        data = asdict(self)
        data["published_at"] = self.published_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        data["authors"] = list(self.authors)
        data["categories"] = list(self.categories)
        return data


def _text(element: ElementTree.Element, path: str) -> str | None:
    node = element.find(path, NS)
    if node is None or node.text is None:
        return None
    return " ".join(node.text.split())


def _parse_datetime(value: str | None, field: str) -> datetime:
    if not value:
        raise ArxivAPIError(f"arXiv entry is missing required field: {field}")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise ArxivAPIError(f"Invalid arXiv datetime in {field}: {value}") from exc


def parse_entry(entry: ElementTree.Element) -> ArxivRecord:
    entry_url = _text(entry, "atom:id")
    if not entry_url:
        raise ArxivAPIError("arXiv entry is missing its id")

    identifier = normalize_arxiv_identifier(entry_url)
    arxiv_id = identifier.base_id

    title = _text(entry, "atom:title")
    abstract = _text(entry, "atom:summary")
    if not title or abstract is None:
        raise ArxivAPIError(f"arXiv entry {arxiv_id} is missing title or abstract")

    published_at = _parse_datetime(_text(entry, "atom:published"), "published")
    updated_at = _parse_datetime(_text(entry, "atom:updated"), "updated")
    authors = tuple(
        " ".join((node.text or "").split())
        for node in entry.findall("atom:author/atom:name", NS)
        if node.text and node.text.strip()
    )
    categories = tuple(
        category.attrib["term"]
        for category in entry.findall("atom:category", NS)
        if category.attrib.get("term")
    )
    primary_node = entry.find("arxiv:primary_category", NS)
    primary_category = (
        primary_node.attrib.get("term") if primary_node is not None else None
    )

    pdf_url = None
    for link in entry.findall("atom:link", NS):
        if (
            link.attrib.get("title") == "pdf"
            or link.attrib.get("type") == "application/pdf"
        ):
            pdf_url = link.attrib.get("href")
            break

    return ArxivRecord(
        arxiv_id=arxiv_id,
        version=identifier.version,
        title=title,
        abstract=abstract,
        abs_url=f"https://arxiv.org/abs/{arxiv_id}",
        pdf_url=pdf_url,
        published_at=published_at,
        updated_at=updated_at,
        authors=authors,
        categories=categories,
        primary_category=primary_category,
        doi=_text(entry, "arxiv:doi"),
        journal_reference=_text(entry, "arxiv:journal_ref"),
        comment=_text(entry, "arxiv:comment"),
        raw_identifier=identifier.raw,
    )


def parse_feed(xml_content: str | bytes) -> list[ArxivRecord]:
    try:
        root = ElementTree.fromstring(xml_content)
    except ElementTree.ParseError as exc:
        raise ArxivAPIError("arXiv returned malformed Atom XML") from exc
    return [parse_entry(entry) for entry in root.findall("atom:entry", NS)]


class ArxivClient:
    """Synchronous client for the official arXiv Atom API."""

    def __init__(
        self,
        *,
        api_url: str = DEFAULT_API_URL,
        page_size: int = 100,
        # arXiv deep pages can take well over 30s under load.
        timeout: float = 90.0,
        delay_seconds: float = 3.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 10.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if delay_seconds < 0:
            raise ValueError("delay_seconds cannot be negative")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")

        self.api_url = api_url
        self.page_size = page_size
        self.delay_seconds = delay_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": "AI-Data-Radar/0.1 (metadata research client)"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def search(
        self,
        search_query: str,
        *,
        max_results: int = 100,
        start: int = 0,
        sort_by: str = "submittedDate",
        sort_order: str = "descending",
    ) -> list[ArxivRecord]:
        if not search_query.strip():
            raise ValueError("search_query cannot be empty")
        if not 1 <= max_results <= MAX_RESULTS:
            raise ValueError(f"max_results must be between 1 and {MAX_RESULTS}")
        if start < 0:
            raise ValueError("start cannot be negative")
        if sort_by not in {"relevance", "lastUpdatedDate", "submittedDate"}:
            raise ValueError("Unsupported sort_by value")
        if sort_order not in {"ascending", "descending"}:
            raise ValueError("sort_order must be ascending or descending")

        records: list[ArxivRecord] = []
        current_start = start

        while len(records) < max_results:
            requested = min(self.page_size, max_results - len(records))
            params = {
                "search_query": search_query,
                "start": current_start,
                "max_results": requested,
                "sortBy": sort_by,
                "sortOrder": sort_order,
            }
            page = self._fetch_page(params)
            records.extend(page)
            if len(page) < requested:
                break
            current_start += len(page)
            if len(records) < max_results and self.delay_seconds:
                time.sleep(self.delay_seconds)

        return records[:max_results]

    def _fetch_page(self, params: dict) -> list[ArxivRecord]:
        """GET one page, retrying timeouts, dropped connections, 429 and 5xx."""
        attempt = 0
        while True:
            try:
                response = self._client.get(self.api_url, params=params)
                response.raise_for_status()
                return parse_feed(response.content)
            except httpx.HTTPError as exc:
                transient = isinstance(exc, httpx.TransportError) or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and (
                        exc.response.status_code == 429
                        or exc.response.status_code >= 500
                    )
                )
                if not transient or attempt >= self.max_retries:
                    raise ArxivAPIError(f"arXiv API request failed: {exc}") from exc
                attempt += 1
                wait = self.retry_backoff_seconds * attempt
                logger.warning(
                    "arXiv request failed (%s); retry %d/%d in %.0fs",
                    exc,
                    attempt,
                    self.max_retries,
                    wait,
                )
                if wait:
                    time.sleep(wait)
