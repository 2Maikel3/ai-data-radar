"""Fetch the readable text of a web page (blog posts), politely.

Respects robots.txt, identifies itself, limits size and time, and only keeps
the main text. Failures raise ``FullTextError``; callers record them so the
same page is not retried forever.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Self
from urllib import robotparser
from urllib.parse import urlsplit

import httpx

USER_AGENT = "AI-Data-Radar/0.1 (personal reader)"
MAX_BYTES = 2_000_000
MAX_TEXT_CHARS = 20_000
MIN_ARTICLE_CHARS = 500


class FullTextError(RuntimeError):
    pass


class _Extractor(HTMLParser):
    _SKIP = frozenset(
        {
            "script",
            "style",
            "nav",
            "header",
            "footer",
            "aside",
            "form",
            "noscript",
            "svg",
        }
    )
    _BLOCK = frozenset(
        {"p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr", "section"}
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.everything: list[str] = []
        self.main: list[str] = []
        self._skip = 0
        self._in_main = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self._SKIP:
            self._skip += 1
        elif tag in ("article", "main"):
            self._in_main += 1
        elif tag in self._BLOCK and not self._skip:
            self.everything.append(" ")
            if self._in_main:
                self.main.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._skip:
            self._skip -= 1
        elif tag in ("article", "main") and self._in_main:
            self._in_main -= 1

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        self.everything.append(data)
        if self._in_main:
            self.main.append(data)


def extract_text(html_content: str) -> str:
    parser = _Extractor()
    parser.feed(html_content)
    parser.close()
    main = " ".join("".join(parser.main).split())
    text = (
        main
        if len(main) >= MIN_ARTICLE_CHARS
        else " ".join("".join(parser.everything).split())
    )
    return re.sub(r"\s+", " ", text)[:MAX_TEXT_CHARS]


class FullTextClient:
    def __init__(
        self, *, timeout: float = 20.0, http_client: httpx.Client | None = None
    ) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True
        )
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser = robotparser.RobotFileParser()
            try:
                response = self._client.get(f"{origin}/robots.txt")
                if response.status_code == 200:
                    parser.parse(response.text.splitlines())
                    self._robots[origin] = parser
                else:
                    self._robots[origin] = None  # no robots.txt: allowed
            except httpx.HTTPError:
                self._robots[origin] = None
        parser = self._robots[origin]
        return parser is None or parser.can_fetch(USER_AGENT, url)

    def fetch_text(self, url: str) -> str:
        if urlsplit(url).scheme not in {"http", "https"}:
            raise FullTextError("unsupported URL scheme")
        if not self._allowed(url):
            raise FullTextError("blocked by robots.txt")
        try:
            response = self._client.get(url)
        except httpx.HTTPError as exc:
            raise FullTextError(f"request failed: {exc}") from exc
        if response.is_error:
            raise FullTextError(f"HTTP {response.status_code}")
        if "html" not in response.headers.get("content-type", "html"):
            raise FullTextError("not an HTML page")
        if len(response.content) > MAX_BYTES:
            raise FullTextError("page too large")
        text = extract_text(response.text)
        if len(text) < 200:
            raise FullTextError("no readable text found")
        return text
