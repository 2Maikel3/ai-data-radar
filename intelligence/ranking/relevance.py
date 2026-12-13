"""Transparent, rule-based relevance score. No AI involved.

It follows the documented proposal (novelty 25 %, impact 25 %, AI/data
relevance 20 %, practical applicability 15 %, evidence quality 15 %) and adds
a personal-interest component learnt from the user's library. Every component
is a heuristic from data we really have; when a component cannot be computed
for a document it is ``None`` and the remaining weights are renormalised,
instead of inventing a neutral value. The result is an ordering aid, not a
measurement of how good a paper is.

Heuristics (all in this file so they are easy to tune):
* novelty: publication freshness, half-life 14 days;
* impact: only for releases, from the semantic-version bump (major > minor >
  patch, pre-releases lowest); unknown for papers and models;
* AI/data relevance: how close the document's topics are to AI, data science
  and data engineering;
* applicability and evidence: fixed by content type (software releases are
  directly usable and primary sources; blog posts are secondary, opinionated
  sources; preprints are not peer reviewed);
* interest: share of the document's topics the user saved or is reading,
  minus the share of topics of documents they discarded.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

WEIGHTS = {
    "novelty": 0.25,
    "impact": 0.25,
    "ai_data": 0.20,
    "applicability": 0.15,
    "evidence": 0.15,
    "interest": 0.25,
}
HALF_LIFE_DAYS = 14.0

CORE_TOPICS = {
    "machine-learning",
    "artificial-intelligence",
    "data-science",
    "data-engineering",
    "natural-language-processing",
    "databases",
    "information-retrieval",
    "multi-agent-systems",
}
ADJACENT_TOPICS = {
    "computer-vision",
    "statistics",
    "software-engineering",
    "distributed-computing",
    "performance",
    "neural-and-evolutionary-computing",
    "speech-and-audio",
    "programming-languages",
}
OTHER_TOPIC_VALUE = 0.3
APPLICABILITY = {"release": 0.9, "model": 0.8, "article": 0.6, "research": 0.4}
EVIDENCE = {"release": 0.9, "model": 0.6, "article": 0.5, "research": 0.4}
LIKED_STATUSES = {"to_review", "reading", "understood", "implemented"}
DISLIKED_STATUSES = {"discarded"}


class TopicPreferences(set[str]):
    """Liked topic slugs, carrying the disliked ones as ``.disliked``.

    A ``set`` subclass so every caller that already passes ``liked`` around
    keeps working unchanged.
    """

    def __init__(self, liked=(), disliked=(), liked_entities=(), disliked_entities=()):
        super().__init__(liked)
        self.disliked: frozenset[str] = frozenset(disliked)
        self.liked_entities: frozenset[str] = frozenset(liked_entities)
        self.disliked_entities: frozenset[str] = frozenset(disliked_entities)


_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
_PRERELEASE = re.compile(
    r"\b(?:rc|alpha|beta|dev|pre)\d*\b|\d(?:a|b|rc)\d+", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class Relevance:
    score: int  # 0-100
    components: dict[str, float | None]


def _novelty(published_at: datetime | None, now: datetime) -> float | None:
    if published_at is None:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=UTC)
    age_days = max((now - published_at).total_seconds() / 86400, 0.0)
    return 0.5 ** (age_days / HALF_LIFE_DAYS)


def _impact(content_type: str, title: str) -> float | None:
    if content_type != "release":
        return None
    match = _VERSION.search(title)
    if match is None:
        return None
    if _PRERELEASE.search(title):
        return 0.2
    _, minor, patch = match.group(1), int(match.group(2)), int(match.group(3) or 0)
    if patch > 0:
        return 0.3
    return 0.6 if minor > 0 else 1.0


def _ai_data(topics: Iterable[str]) -> float | None:
    values = [
        1.0 if t in CORE_TOPICS else 0.6 if t in ADJACENT_TOPICS else OTHER_TOPIC_VALUE
        for t in topics
    ]
    return max(values) if values else None


def _share_interest(items: list[str], liked: set | frozenset, disliked) -> float | None:
    if not items or not (liked or disliked):
        return None
    liked_share = sum(t in liked for t in items) / len(items)
    disliked_share = sum(t in disliked for t in items) / len(items)
    return max(0.0, liked_share - disliked_share)


def _interest(
    topics: list[str], liked_topics: set[str], entities: Sequence[str] = ()
) -> float | None:
    """Best of the category match and the entity match (named tools/labs/models)."""
    by_topic = _share_interest(
        topics, liked_topics, getattr(liked_topics, "disliked", frozenset())
    )
    by_entity = _share_interest(
        list(entities),
        getattr(liked_topics, "liked_entities", frozenset()),
        getattr(liked_topics, "disliked_entities", frozenset()),
    )
    found = [v for v in (by_topic, by_entity) if v is not None]
    return max(found) if found else None


def liked_topics(entries: Iterable[tuple[str, Iterable[str]]]) -> set[str]:
    """Topics of documents saved with a positive status: ``(status, slugs)``."""
    return {
        slug for status, slugs in entries if status in LIKED_STATUSES for slug in slugs
    }


def score_document(
    *,
    content_type: str,
    title: str,
    published_at: datetime | None,
    topics: list[str],
    liked: set[str] | None = None,
    entities: Sequence[str] = (),
    now: datetime | None = None,
) -> Relevance:
    components: dict[str, float | None] = {
        "novelty": _novelty(published_at, now or datetime.now(UTC)),
        "impact": _impact(content_type, title),
        "ai_data": _ai_data(topics),
        "applicability": APPLICABILITY.get(content_type),
        "evidence": EVIDENCE.get(content_type),
        "interest": _interest(topics, liked if liked is not None else set(), entities),
    }
    available = {k: v for k, v in components.items() if v is not None}
    total_weight = sum(WEIGHTS[k] for k in available)
    if total_weight == 0:
        return Relevance(0, components)
    value = sum(WEIGHTS[k] * v for k, v in available.items()) / total_weight
    return Relevance(round(value * 100), components)
