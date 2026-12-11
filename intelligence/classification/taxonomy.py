"""Internal technology taxonomy.

The taxonomy is defined in code so it is versioned with the mappings that
reference it. ``slug`` is the stable identity; names and descriptions may be
edited freely. Parents must be declared before their children.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TaxonomyNode:
    slug: str
    name: str
    parent_slug: str | None = None
    description: str | None = None


TAXONOMY: tuple[TaxonomyNode, ...] = (
    # Artificial intelligence
    TaxonomyNode(
        "artificial-intelligence",
        "Artificial Intelligence",
        description="General AI research: reasoning, planning, agents, knowledge.",
    ),
    TaxonomyNode(
        "natural-language-processing",
        "Natural Language Processing",
        "artificial-intelligence",
        "Language models, text understanding and generation.",
    ),
    TaxonomyNode(
        "computer-vision",
        "Computer Vision",
        "artificial-intelligence",
        "Image and video understanding and generation.",
    ),
    TaxonomyNode(
        "speech-and-audio",
        "Speech and Audio",
        "artificial-intelligence",
        "Speech recognition, synthesis and audio processing.",
    ),
    TaxonomyNode(
        "robotics",
        "Robotics",
        "artificial-intelligence",
        "Embodied AI, control and robot learning.",
    ),
    TaxonomyNode(
        "multi-agent-systems",
        "Multi-Agent Systems",
        "artificial-intelligence",
        "Interacting agents, coordination and agent frameworks.",
    ),
    TaxonomyNode(
        "information-retrieval",
        "Information Retrieval",
        "artificial-intelligence",
        "Search, ranking, recommendation and retrieval-augmented systems.",
    ),
    # Machine learning
    TaxonomyNode(
        "machine-learning",
        "Machine Learning",
        description="Learning algorithms, theory and training methods.",
    ),
    TaxonomyNode(
        "neural-and-evolutionary-computing",
        "Neural and Evolutionary Computing",
        "machine-learning",
        "Neural network architectures and evolutionary methods.",
    ),
    # Data science
    TaxonomyNode(
        "data-science",
        "Data Science",
        description="Statistics, analysis and applied data modelling.",
    ),
    TaxonomyNode(
        "statistics",
        "Statistics",
        "data-science",
        "Statistical methodology, computation and theory.",
    ),
    # Data engineering
    TaxonomyNode(
        "data-engineering",
        "Data Engineering",
        description="Data storage, processing and infrastructure.",
    ),
    TaxonomyNode(
        "databases",
        "Databases",
        "data-engineering",
        "Database systems, query processing and data management.",
    ),
    TaxonomyNode(
        "distributed-computing",
        "Distributed Computing",
        "data-engineering",
        "Distributed, parallel and cluster computing.",
    ),
    # Software engineering
    TaxonomyNode(
        "software-engineering",
        "Software Engineering",
        description="Building, testing and maintaining software.",
    ),
    TaxonomyNode(
        "programming-languages",
        "Programming Languages",
        "software-engineering",
        "Language design, compilers and program analysis.",
    ),
    TaxonomyNode(
        "performance",
        "Performance",
        "software-engineering",
        "Performance measurement and optimisation.",
    ),
    # Cross-cutting
    TaxonomyNode(
        "security-and-privacy",
        "Security and Privacy",
        description="Security, privacy and cryptography, including ML security.",
    ),
    TaxonomyNode(
        "ai-and-society",
        "AI and Society",
        description="Ethics, policy, fairness and societal impact of computing.",
    ),
)


def taxonomy_by_slug() -> dict[str, TaxonomyNode]:
    return {node.slug: node for node in TAXONOMY}
