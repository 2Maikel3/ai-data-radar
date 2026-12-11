"""Regression tests for arXiv identifier normalization.

Classic (pre-April 2007) identifiers contain a slash, e.g. ``hep-th/9901001``.
They were previously truncated to the trailing number, which made unrelated
papers such as ``hep-th/9901001`` and ``math/9901001`` collide.
"""

import pytest

from ingestion.connectors.arxiv import (
    ArxivAPIError,
    normalize_arxiv_identifier,
    parse_feed,
)


@pytest.mark.parametrize(
    ("value", "base_id", "version"),
    [
        ("http://arxiv.org/abs/2501.01234v2", "2501.01234", "v2"),
        ("http://arxiv.org/abs/2501.01234v12", "2501.01234", "v12"),
        ("https://arxiv.org/abs/0704.0001v1", "0704.0001", "v1"),
        ("https://arxiv.org/pdf/2501.01234v3", "2501.01234", "v3"),
        ("https://arxiv.org/pdf/2501.01234v3.pdf", "2501.01234", "v3"),
        ("2501.01234", "2501.01234", None),
        ("arXiv:2501.01234v1", "2501.01234", "v1"),
        ("http://arxiv.org/abs/hep-th/9901001v1", "hep-th/9901001", "v1"),
        ("http://arxiv.org/abs/math/9901001v2", "math/9901001", "v2"),
        ("http://arxiv.org/abs/cond-mat/0102536v1", "cond-mat/0102536", "v1"),
        ("http://arxiv.org/abs/math.GT/0309136v1", "math/0309136", "v1"),
        ("hep-th/9901001", "hep-th/9901001", None),
        ("arXiv:HEP-TH/9901001v3", "hep-th/9901001", "v3"),
        ("2501.01234v007", "2501.01234", "v7"),
    ],
)
def test_normalize_arxiv_identifier(value, base_id, version):
    identifier = normalize_arxiv_identifier(value)

    assert identifier.base_id == base_id
    assert identifier.version == version
    assert identifier.raw == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "9901001",
        "2501.123",
        "2501.01234v",
        "2501.01234v0",
        "hep-th/990100",
        "https://arxiv.org/list/cs.AI/recent",
        "https://example.org/abs/",
    ],
)
def test_normalize_arxiv_identifier_rejects_unknown_formats(value):
    with pytest.raises(ArxivAPIError, match="Invalid arXiv identifier"):
        normalize_arxiv_identifier(value)


def make_entry(entry_id: str) -> str:
    return f"""
<entry xmlns="http://www.w3.org/2005/Atom">
  <id>{entry_id}</id>
  <published>1999-01-04T00:00:00Z</published>
  <updated>1999-01-05T00:00:00Z</updated>
  <title>Title of {entry_id}</title>
  <summary>Abstract</summary>
</entry>
"""


def make_feed(*entries: str) -> str:
    return '<feed xmlns="http://www.w3.org/2005/Atom">' + "".join(entries) + "</feed>"


def test_parse_feed_keeps_archive_of_classic_identifiers():
    records = parse_feed(
        make_feed(
            make_entry("http://arxiv.org/abs/hep-th/9901001v1"),
            make_entry("http://arxiv.org/abs/math/9901001v2"),
        )
    )

    assert [record.arxiv_id for record in records] == [
        "hep-th/9901001",
        "math/9901001",
    ]
    assert [record.version for record in records] == ["v1", "v2"]
    assert records[0].abs_url == "https://arxiv.org/abs/hep-th/9901001"
    assert records[1].abs_url == "https://arxiv.org/abs/math/9901001"


def test_parse_feed_preserves_raw_identifier_in_metadata():
    entry_id = "http://arxiv.org/abs/math.GT/0309136v1"
    record = parse_feed(make_feed(make_entry(entry_id)))[0]

    assert record.arxiv_id == "math/0309136"
    assert record.raw_identifier == entry_id
    assert record.to_metadata()["raw_identifier"] == entry_id


def test_parse_feed_does_not_invent_missing_version():
    record = parse_feed(make_feed(make_entry("http://arxiv.org/abs/2501.01234")))[0]

    assert record.version is None


def test_parse_feed_rejects_unrecognized_identifier():
    with pytest.raises(ArxivAPIError, match="Invalid arXiv identifier"):
        parse_feed(make_feed(make_entry("http://arxiv.org/abs/not-an-id")))
