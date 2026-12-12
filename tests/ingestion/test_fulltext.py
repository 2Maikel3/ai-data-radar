import httpx
import pytest

from backend.app.services.library_summaries import summarize_library
from database.repositories.document_content_repository import get_full_text
from database.repositories.document_repository import DocumentRepository
from ingestion.connectors.fulltext import FullTextClient, FullTextError, extract_text
from ingestion.pipeline.fulltext_service import fetch_pending_fulltext
from intelligence.summarization.digest import source_text

BODY = "Real content. " * 60
PAGE = (
    "<html><body><nav>MENU LINKS</nav><article><h1>Title</h1><p>"
    + BODY
    + "</p></article><footer>FOOTER</footer><script>evil()</script></body></html>"
)


def test_extract_prefers_article_and_drops_chrome():
    text = extract_text(PAGE)
    assert "Real content." in text
    assert "MENU" not in text and "FOOTER" not in text and "evil" not in text


def client_for(handler):
    return FullTextClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_robots_txt_is_respected():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    with client_for(handler) as client:
        assert "Real content" in client.fetch_text("https://x.example/public")
        with pytest.raises(FullTextError, match="robots"):
            client.fetch_text("https://x.example/private/post")


def test_errors_are_reported():
    with (
        client_for(lambda r: httpx.Response(404)) as client,
        pytest.raises(FullTextError),
    ):
        client.fetch_text("https://x.example/a")


class Fetcher:
    def __init__(self, texts):
        self.texts = texts
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def fetch_text(self, url):
        self.calls.append(url)
        value = self.texts[url]
        if value is None:
            raise FullTextError("nope")
        return value


def add_article(session, url, abstract="short"):
    return DocumentRepository(session).create(
        title=f"post {url}",
        content_type="article",
        status="active",
        canonical_url=url,
        abstract=abstract,
    )


def test_pending_articles_get_text_and_failures_are_not_retried(db_session):
    good = add_article(db_session, "https://a.example/good")
    bad = add_article(db_session, "https://a.example/bad")
    add_article(db_session, "https://a.example/long", abstract="x" * 2000)
    db_session.commit()
    fetcher = Fetcher(
        {"https://a.example/good": "full text here", "https://a.example/bad": None}
    )

    stats = fetch_pending_fulltext(db_session, lambda: fetcher)
    again = fetch_pending_fulltext(db_session, lambda: Fetcher({}))

    assert (stats.pending, stats.fetched, stats.failed) == (2, 1, 1)
    assert again.pending == 0
    assert get_full_text(db_session, good.id) == "full text here"
    assert get_full_text(db_session, bad.id) is None
    assert source_text(db_session, good) == "full text here"
    assert source_text(db_session, bad) == "short"


def test_library_summary_uses_full_text(db_session):
    from backend.app.services import library
    from tests.backend.test_library_summaries import Provider

    doc = add_article(db_session, "https://a.example/z")
    db_session.commit()
    fetch_pending_fulltext(
        db_session, lambda: Fetcher({"https://a.example/z": "THE FULL BODY"})
    )
    library.set_status(db_session, doc.id, "reading")
    db_session.commit()

    class Spy(Provider):
        def generate_json(self, *, system, prompt, schema):
            self.last = prompt
            return super().generate_json(system=system, prompt=prompt, schema=schema)

    provider = Spy()
    summarize_library(db_session, provider)
    assert "THE FULL BODY" in provider.last
