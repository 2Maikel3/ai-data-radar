from datetime import UTC, datetime, timedelta

import pytest

from intelligence.ranking.relevance import liked_topics, score_document

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def score(**overrides):
    base = {
        "content_type": "research",
        "title": "A paper",
        "published_at": NOW,
        "topics": ["machine-learning"],
    }
    return score_document(now=NOW, **{**base, **overrides})


def test_fresher_documents_score_higher():
    fresh = score(published_at=NOW)
    old = score(published_at=NOW - timedelta(days=120))
    assert fresh.score > old.score
    assert fresh.components["novelty"] == pytest.approx(1.0)


def test_unknown_components_are_none_and_not_invented():
    result = score(published_at=None, topics=[])
    assert result.components["novelty"] is None
    assert result.components["ai_data"] is None
    assert result.components["impact"] is None  # papers have no version bump
    assert result.components["interest"] is None
    # Remaining components (applicability, evidence) still produce a score.
    assert 0 < result.score <= 100


def test_release_impact_follows_the_version_bump():
    def impact(title):
        return score(content_type="release", title=title).components["impact"]

    assert impact("lib 3.0.0") == 1.0
    assert impact("lib 3.12.0") == 0.6
    assert impact("lib 3.12.1") == 0.3
    assert impact("lib 3.12.0rc1") == 0.2
    assert impact("lib nightly") is None


def test_core_topics_beat_peripheral_ones():
    core = score(topics=["data-science"]).components["ai_data"]
    adjacent = score(topics=["robotics"]).components["ai_data"]
    assert core == 1.0 and adjacent < core


def test_interest_comes_from_the_library():
    liked = liked_topics(
        [
            ("understood", ["databases"]),
            ("discarded", ["robotics"]),
            ("to_review", ["statistics"]),
        ]
    )
    assert liked == {"databases", "statistics"}  # saving to review counts as interest
    assert score(topics=["databases"], liked=liked).components["interest"] == 1.0
    assert (
        score(topics=["databases", "robotics"], liked=liked).components["interest"]
        == 0.5
    )
    assert score(topics=["databases"], liked=set()).components["interest"] is None


def test_articles_do_not_outrank_releases_just_for_missing_components():
    now = datetime(2026, 12, 12, tzinfo=UTC)
    common = {"published_at": now, "topics": ["machine-learning"], "now": now}
    article = score_document(content_type="article", title="A post", **common)
    release = score_document(content_type="release", title="lib 2.0.0", **common)
    assert article.components["applicability"] is not None
    assert article.components["evidence"] is not None
    assert article.score < release.score


def test_discarded_topics_lower_interest():
    from intelligence.ranking.relevance import TopicPreferences

    now = datetime(2026, 12, 12, tzinfo=UTC)
    common = {
        "content_type": "research",
        "title": "t",
        "published_at": now,
        "topics": ["robotics"],
        "now": now,
    }
    neutral = score_document(liked={"machine-learning"}, **common)
    penalised = score_document(
        liked=TopicPreferences({"machine-learning"}, {"robotics"}), **common
    )
    assert penalised.components["interest"] == 0.0
    assert penalised.score <= neutral.score
    only_dislikes = score_document(liked=TopicPreferences((), {"robotics"}), **common)
    assert only_dislikes.components["interest"] == 0.0
    assert (
        score_document(liked=TopicPreferences(), **common).components["interest"]
        is None
    )


def test_entity_preferences_raise_and_lower_interest():
    from datetime import UTC, datetime

    from intelligence.ranking.relevance import TopicPreferences, score_document

    prefs = TopicPreferences(liked_entities={"DuckDB"}, disliked_entities={"Sora"})
    base = {
        "content_type": "article",
        "title": "x",
        "published_at": datetime.now(UTC),
        "topics": ["databases"],
        "liked": prefs,
    }
    liked = score_document(entities=["DuckDB"], **base)
    disliked = score_document(entities=["Sora"], **base)
    assert liked.components["interest"] == 1.0
    assert disliked.components["interest"] == 0.0
    assert liked.score > disliked.score
