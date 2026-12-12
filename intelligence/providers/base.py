"""Provider-independent LLM interface (see ADR-006).

Application services depend only on ``LLMProvider``. Concrete providers
(local Ollama today, a hosted API later) implement it and report usage so
tokens and cost can be tracked uniformly.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol


class LLMProviderError(RuntimeError):
    """Raised when a provider is unreachable or returns unusable output."""


@dataclass(frozen=True, slots=True)
class LLMUsage:
    input_tokens: int
    output_tokens: int
    # None means "unknown"; a local model is a known zero.
    estimated_cost: Decimal | None


@dataclass(frozen=True, slots=True)
class LLMResult:
    """A parsed JSON object plus the facts needed to trace it."""

    data: dict[str, Any]
    provider: str
    model_name: str
    usage: LLMUsage


class LLMProvider(Protocol):
    provider_name: str
    model_name: str

    def generate_json(
        self,
        *,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> LLMResult:
        """Return one JSON object conforming to ``schema``."""
        ...
