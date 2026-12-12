import json
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select

from database.models.document import Document
from database.repositories.document_repository import DocumentRepository
from ingestion.connectors.feeds import (
    FeedClient,
    FeedError,
    FeedItem,
    HackerNewsClient,
    normalize_url,
    parse_feed,
)
from ingestion.pipeline.feeds_service import (
    ArticleIngestionService,
    fetch_feed_batches,
)
from ingestion.sources.feeds_config import FeedSpec, parse_feeds
from ingestion.sources.watchlist import WatchlistError

RSS = b"""<?xml version="1.0"?><rss version="2.0"
 xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>
<item><title>Hello &amp; welcome</title>
<link>https://Blog.example/post/?utm_source=x&amp;id=2#top</link>
<description>&lt;p&gt;First &lt;b&gt;post&lt;/b&gt;&lt;script&gt;evil()&lt;/script&gt;&lt;/p&gt;</description>
<pubDate>Mon, 07 Dec 2026 10:00:00 GMT</pubDate><dc:creator>Ann</dc:creator></item>
<item><title>No link</title></item></channel></rss>"""

ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom post</title>
<link rel="alternate" href="https://b.example/a/"/><summary>Body</summary>
<updated>2026-12-08T09:00:00Z</updated><author><name>Bob</name></author></entry></feed>"""


def test_parse_rss_cleans_html_and_urls():
    [item] = parse_feed(RSS, "Blog")
    assert item.title == "Hello & welcome"
    assert item.url == "https://blog.example/post?id=2"
    assert item.summary == "First post"
    assert item.published_at == datetime(2026, 12, 7, 10, tzinfo=UTC)
    assert item.author == "Ann"


def test_parse_atom():
    [item] = parse_feed(ATOM, "Blog")
    assert (item.url, item.author) == ("https://b.example/a", "Bob")
    assert item.published_at == datetime(2026, 12, 8, 9, tzinfo=UTC)


def test_malformed_xml_and_unknown_format_raise():
    with pytest.raises(FeedError):
        parse_feed(b"<rss", "x")
    with pytest.raises(FeedError):
        parse_feed(b"<html/>", "x")


def test_normalize_url_drops_tracking_and_fragment():
    assert normalize_url("HTTPS://A.io/x/?utm_medium=e&b=1#f") == "https://a.io/x?b=1"


def test_feed_client_http_error():
    transport = httpx.MockTransport(lambda r: httpx.Response(500))
    http = httpx.Client(transport=transport)
    with FeedClient(http_client=http) as client, pytest.raises(FeedError):
        client.fetch("x", "https://x.example/feed")


def test_hacker_news_client_parses_hits():
    payload = {
        "hits": [
            {
                "objectID": "42",
                "title": "Show HN: thing",
                "url": "https://thing.example/?utm_source=hn",
                "points": 321,
                "num_comments": 10,
                "author": "pg",
                "created_at": "2026-12-09T10:00:00Z",
            },
            {"objectID": "43", "title": "Ask HN: text only", "url": None},
            {"title": "missing id"},
        ]
    }
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=payload))
    with HackerNewsClient(http_client=httpx.Client(transport=transport)) as client:
        items = client.search("llm")
    assert [i.url for i in items] == [
        "https://thing.example/",
        "https://news.ycombinator.com/item?id=43",
    ]
    assert items[0].extra["hn_points"] == 321
    assert "hn_points" not in items[0].stable_metadata()
    json.dumps(items[0].observation_metadata())


def test_config_validation():
    ok = parse_feeds(
        {"feed": [{"name": "A", "url": "https://a.example/f", "categories": []}]}
    )
    assert ok.feeds[0].name == "A"
    with pytest.raises(WatchlistError):
        parse_feeds({"feed": [{"name": "A", "url": "ftp://a"}]})
    with pytest.raises(WatchlistError):
        parse_feeds(
            {"feed": [{"name": "A", "url": "https://a", "categories": ["nope"]}]}
        )


def item(url="https://b.example/a", title="T", summary="S"):
    return FeedItem(
        url=url,
        title=title,
        summary=summary,
        published_at=datetime(2026, 12, 1, tzinfo=UTC),
        author="x",
        feed="F",
    )


def service(session):
    return ArticleIngestionService(
        session, source_name="Blogs", connector_type="feeds", base_url=None
    )


def count(session):
    return session.scalar(select(func.count()).select_from(Document))


def test_ingest_is_idempotent_and_updates_changes(db_session):
    first = service(db_session).run([((), [item()])])
    assert (first.status, first.items_created) == ("completed", 1)

    again = service(db_session).run([((), [item()])])
    assert (again.items_created, again.items_skipped) == (0, 1)

    edited = service(db_session).run([((), [item(title="T2")])])
    assert edited.items_updated == 1
    assert count(db_session) == 1


def test_same_url_from_two_batches_is_one_document(db_session):
    result = service(db_session).run([((), [item()]), ((), [item()])])
    assert result.items_created == 1 and result.items_skipped == 1
    assert count(db_session) == 1


def test_partial_and_failed_runs(db_session):
    partial = service(db_session).run([((), [item()])], ["feed A: boom"])
    assert partial.status == "partial" and "boom" in partial.error_message
    failed = service(db_session).run([], ["feed A: boom"])
    assert failed.status == "failed"


def test_failing_feed_does_not_block_others():
    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def fetch(self, name, url, *, limit=15):
            if name == "bad":
                raise FeedError("down")
            return [item()]

    feeds = [FeedSpec("bad", "https://x/f", ()), FeedSpec("good", "https://y/f", ())]
    batches, errors = fetch_feed_batches(feeds, Client)
    assert len(batches) == 1 and errors == ["bad: down"]


def test_same_title_from_another_url_is_not_a_second_document(db_session):
    service(db_session).run(
        [((), [item(url="https://a.example/p", title="A long enough shared title")])]
    )
    again = service(db_session).run(
        [
            (
                (),
                [
                    item(
                        url="https://b.example/other",
                        title="A long enough: Shared Title!",
                    )
                ],
            )
        ]
    )
    assert again.items_created == 0 and again.items_skipped == 1
    assert count(db_session) == 1
    # the alias is remembered: no work the next time either
    third = service(db_session).run(
        [
            (
                (),
                [
                    item(
                        url="https://b.example/other",
                        title="A long enough: Shared Title!",
                    )
                ],
            )
        ]
    )
    assert third.items_created == 0 and count(db_session) == 1


def test_short_titles_are_never_merged(db_session):
    result = service(db_session).run(
        [
            (
                (),
                [
                    item(url="https://a.example/1", title="News"),
                    item(url="https://a.example/2", title="News"),
                ],
            )
        ]
    )
    assert result.items_created == 2


def test_arxiv_link_maps_to_the_existing_paper(db_session):
    from database.repositories.document_identifier_repository import (
        DocumentIdentifierRepository,
    )

    paper = DocumentRepository(db_session).create(
        title="Some paper", content_type="research", status="active"
    )
    DocumentIdentifierRepository(db_session).create(
        document_id=paper.id, identifier_type="arxiv", identifier_value="2612.01234"
    )
    db_session.commit()

    result = service(db_session).run(
        [
            (
                (),
                [
                    item(
                        url="https://arxiv.org/abs/2612.01234v2",
                        title="HN title for it",
                    )
                ],
            )
        ]
    )

    assert result.items_created == 0 and count(db_session) == 1
