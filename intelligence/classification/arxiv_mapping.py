"""Deterministic mapping from arXiv subject categories to the internal taxonomy.

Only categories listed here are mapped; anything else is ignored rather than
guessed. See https://arxiv.org/category_taxonomy for the arXiv codes.
"""

from __future__ import annotations

from collections.abc import Iterable

ARXIV_CATEGORY_TO_TAXONOMY: dict[str, str] = {
    "cs.AI": "artificial-intelligence",
    "cs.CL": "natural-language-processing",
    "cs.CV": "computer-vision",
    "eess.IV": "computer-vision",
    "cs.SD": "speech-and-audio",
    "eess.AS": "speech-and-audio",
    "cs.RO": "robotics",
    "cs.MA": "multi-agent-systems",
    "cs.IR": "information-retrieval",
    "cs.LG": "machine-learning",
    "stat.ML": "machine-learning",
    "cs.NE": "neural-and-evolutionary-computing",
    "stat.ME": "statistics",
    "stat.CO": "statistics",
    "stat.AP": "statistics",
    "stat.TH": "statistics",
    "math.ST": "statistics",
    "cs.DB": "databases",
    "cs.DC": "distributed-computing",
    "cs.SE": "software-engineering",
    "cs.PL": "programming-languages",
    "cs.PF": "performance",
    "cs.CR": "security-and-privacy",
    "cs.CY": "ai-and-society",
}


def map_arxiv_categories(categories: Iterable[str]) -> list[str]:
    """Return the taxonomy slugs for the given arXiv codes, deduplicated in order."""
    slugs: list[str] = []
    for code in categories:
        slug = ARXIV_CATEGORY_TO_TAXONOMY.get(code.strip())
        if slug is not None and slug not in slugs:
            slugs.append(slug)
    return slugs
