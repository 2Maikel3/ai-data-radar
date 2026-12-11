import httpx
import pytest

from ingestion.connectors.github_releases import (
    GithubAPIError,
    GithubReleasesClient,
    parse_release,
)


def release_payload(**overrides):
    payload = {
        "id": 101,
        "tag_name": "v1.2.0",
        "name": "Version 1.2.0",
        "body": "Notes",
        "html_url": "https://github.com/acme/tool/releases/tag/v1.2.0",
        "draft": False,
        "prerelease": False,
        "created_at": "2026-12-01T10:00:00Z",
        "published_at": "2026-12-01T12:00:00Z",
        "author": {"login": "octo"},
    }
    payload.update(overrides)
    return payload


def make_client(handler):
    return GithubReleasesClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_parse_release_normalizes_fields():
    release = parse_release("acme/tool", release_payload())

    assert release.identifier == "acme/tool@v1.2.0"
    assert release.title == "acme/tool Version 1.2.0"
    assert release.published_at.tzinfo is not None
    assert release.author_login == "octo"
    assert release.to_metadata()["published_at"] == "2026-12-01T12:00:00+00:00"


def test_title_keeps_tag_when_name_differs():
    release = parse_release("acme/tool", release_payload(name="Winter release"))
    assert release.title == "acme/tool v1.2.0: Winter release"


def test_parse_release_keeps_unknown_dates_null():
    release = parse_release(
        "acme/tool", release_payload(published_at=None, name=None, body="")
    )
    assert release.published_at is None
    assert release.name is None
    assert release.body is None
    assert release.title == "acme/tool v1.2.0"


def test_parse_release_rejects_malformed_payload():
    with pytest.raises(GithubAPIError):
        parse_release("acme/tool", {"id": 1})


def test_list_releases_skips_drafts_and_sends_headers():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["accept"] = request.headers["accept"]
        return httpx.Response(
            200,
            json=[release_payload(), release_payload(id=102, draft=True)],
        )

    releases = make_client(handler).list_releases("acme/tool", per_page=5)

    assert [r.release_id for r in releases] == [101]
    assert seen["url"] == "https://api.github.com/repos/acme/tool/releases?per_page=5"
    assert seen["accept"] == "application/vnd.github+json"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(404), "not found"),
        (
            httpx.Response(403, headers={"x-ratelimit-remaining": "0"}),
            "rate limit",
        ),
        (httpx.Response(429), "rate limit"),
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(200, content=b"not json"), "Invalid JSON"),
        (httpx.Response(200, json={"message": "x"}), "Unexpected"),
    ],
)
def test_list_releases_errors(response, message):
    client = make_client(lambda request: response)

    with pytest.raises(GithubAPIError, match=message):
        client.list_releases("acme/tool")


def test_network_error_is_wrapped():
    def handler(request):
        raise httpx.ConnectError("offline")

    with pytest.raises(GithubAPIError, match="request failed"):
        make_client(handler).list_releases("acme/tool")
