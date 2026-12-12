"""Vector helpers: float32 packing, normalisation and cosine ranking.

Pure Python on purpose (``math.sumprod``): a personal corpus of a few
thousand documents ranks in milliseconds, and it avoids a numpy dependency.
Revisit if the corpus grows by orders of magnitude or moves to pgvector.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable, Sequence


def normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(math.sumprod(vector, vector))
    if norm == 0:
        raise ValueError("cannot normalise a zero vector")
    return [x / norm for x in vector]


def pack(vector: Sequence[float]) -> bytes:
    """Little-endian float32 bytes."""
    return struct.pack(f"<{len(vector)}f", *vector)


def unpack(data: bytes) -> tuple[float, ...]:
    return struct.unpack(f"<{len(data) // 4}f", data)


def rank(
    query: Sequence[float],
    candidates: Iterable[tuple[str, Sequence[float]]],
    *,
    limit: int,
) -> list[tuple[str, float]]:
    """Best ``limit`` candidates by dot product (cosine for unit vectors)."""
    scored = ((key, math.sumprod(query, vec)) for key, vec in candidates)
    return sorted(scored, key=lambda pair: pair[1], reverse=True)[:limit]


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], *, k: int = 60
) -> list[tuple[str, float]]:
    """Merge ranked id lists; an id high in several lists wins.

    Scores of BM25 and cosine are not comparable, ranks are, hence RRF.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + position)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
