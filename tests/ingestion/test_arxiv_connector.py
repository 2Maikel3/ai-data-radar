from datetime import UTC, datetime

import httpx
import pytest

from ingestion.connectors.arxiv import ArxivAPIError, ArxivClient, parse_feed

ATOM_ENTRY = """
<entry xmlns="http://www.w3.org/2005/Atom"
       xmlns:arxiv="http://arxiv.org/schemas/atom">
  <id>https://arxiv.org/abs/2501.01234v2</id>
  <published>2025-01-03T10:00:00Z</published>
  <updated>2025-01-05T12:30:00Z</updated>
  <title>  A Test Paper   on AI </title>
  <summary> An abstract
    with multiple lines. </summary>
  <author><name>Alice Example</name></author>
  <author><name>Bob Example</name></author>
  <link title="pdf" href="https://arxiv.org/pdf/2501.01234"/>
  <category term="cs.AI"/>
  <category term="cs.LG"/>
  <arxiv:primary_category term="cs.AI"/>
  <arxiv:doi>10.1234/example</arxiv:doi>
  <arxiv:journal_ref>Example Journal</arxiv:journal_ref>
  <arxiv:comment>Accepted paper</arxiv:comment>
</entry>
"""


def make_feed(*entries: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">' + "".join(entries) + "</feed>"
    )


def test_parse_feed_normalizes_atom_entry():
    record = parse_feed(make_feed(ATOM_ENTRY))[0]
    assert record.arxiv_id == "2501.01234"
    assert record.version == "v2"
    assert record.title == "A Test Paper on AI"
    assert record.abstract == "An abstract with multiple lines."
    assert record.abs_url == "https://arxiv.org/abs/2501.01234"
    assert record.pdf_url == "https://arxiv.org/pdf/2501.01234"
    assert record.authors == ("Alice Example", "Bob Example")
    assert record.categories == ("cs.AI", "cs.LG")
    assert record.primary_category == "cs.AI"
    assert record.doi == "10.1234/example"
    assert record.published_at == datetime(2025, 1, 3, 10, 0, tzinfo=UTC)


def test_to_metadata_is_json_serializable():
    import json

    record = parse_feed(make_feed(ATOM_ENTRY))[0]
    encoded = json.dumps(record.to_metadata())
    assert '"arxiv_id": "2501.01234"' in encoded


def test_parse_feed_rejects_malformed_xml():
    with pytest.raises(ArxivAPIError, match="malformed"):
        parse_feed("<feed>")


def test_client_sends_expected_query_parameters():
    requested = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(dict(request.url.params))
        return httpx.Response(200, text=make_feed(ATOM_ENTRY))

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = ArxivClient(http_client=http_client, page_size=10, delay_seconds=0)
        records = client.search("cat:cs.AI", max_results=10)

    assert len(records) == 1
    assert requested[0]["search_query"] == "cat:cs.AI"
    assert requested[0]["start"] == "0"
    assert requested[0]["max_results"] == "10"
    assert requested[0]["sortBy"] == "submittedDate"


def test_client_paginates_until_short_page():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.params["start"])
        if len(calls) == 1:
            return httpx.Response(200, text=make_feed(ATOM_ENTRY))
        return httpx.Response(200, text=make_feed())

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = ArxivClient(http_client=http_client, page_size=1, delay_seconds=0)
        records = client.search("cat:cs.AI", max_results=2)

    assert calls == ["0", "1"]
    assert len(records) == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"page_size": 0},
        {"page_size": 2001},
        {"timeout": 0},
        {"delay_seconds": -1},
    ],
)
def test_client_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        ArxivClient(**kwargs)


def test_search_rejects_invalid_arguments():
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200))
    ) as http_client:
        client = ArxivClient(http_client=http_client, delay_seconds=0)
        with pytest.raises(ValueError):
            client.search("")
        with pytest.raises(ValueError):
            client.search("cat:cs.AI", max_results=30001)
        with pytest.raises(ValueError):
            client.search("cat:cs.AI", start=-1)


def test_client_retries_transient_failures():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("The read operation timed out", request=request)
        if len(calls) == 2:
            return httpx.Response(503)
        return httpx.Response(200, text=make_feed(ATOM_ENTRY))

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = ArxivClient(
            http_client=http_client, delay_seconds=0, retry_backoff_seconds=0
        )
        records = client.search("cat:cs.AI", max_results=10)

    assert len(calls) == 3
    assert len(records) == 1


def test_client_gives_up_after_max_retries():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ReadTimeout("The read operation timed out", request=request)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = ArxivClient(
            http_client=http_client,
            delay_seconds=0,
            max_retries=1,
            retry_backoff_seconds=0,
        )
        with pytest.raises(ArxivAPIError, match="timed out"):
            client.search("cat:cs.AI", max_results=10)

    assert len(calls) == 2


def test_client_does_not_retry_client_errors():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        client = ArxivClient(
            http_client=http_client, delay_seconds=0, retry_backoff_seconds=0
        )
        with pytest.raises(ArxivAPIError):
            client.search("cat:cs.AI", max_results=10)

    assert len(calls) == 1
