from pathlib import Path

import pytest

from ingestion.sources.watchlist import (
    WatchlistError,
    load_watchlist,
    normalize_repo,
    parse_watchlist,
)


def test_repository_watchlist_file_is_valid():
    watchlist = load_watchlist(Path("config/watchlist.toml"))
    assert len(watchlist.github) > 0


def test_normalize_repo():
    assert normalize_repo(" Apache/Spark.git ") == "apache/spark"
    with pytest.raises(WatchlistError):
        normalize_repo("https://github.com/apache/spark")


def test_parse_watchlist_rejects_unknown_category():
    with pytest.raises(WatchlistError, match="unknown categories"):
        parse_watchlist({"github": [{"repo": "a/b", "categories": ["nope"]}]})


def test_parse_watchlist_rejects_duplicates():
    with pytest.raises(WatchlistError, match="duplicate"):
        parse_watchlist({"github": [{"repo": "a/b"}, {"repo": "A/B"}]})
