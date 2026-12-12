"""Local Ollama provider: free, private, no API keys."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any, Self

import httpx

from intelligence.providers.base import LLMProviderError, LLMResult, LLMUsage

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:8b"


class OllamaProvider:
    provider_name = "ollama"

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 300.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def is_available(self) -> bool:
        """True when the server answers and the model is installed."""
        try:
            response = self._client.get(f"{self.base_url}/api/tags", timeout=5.0)
            response.raise_for_status()
            names = {m.get("name") for m in response.json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            return False
        return self.model_name in names

    def generate_json(
        self,
        *,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> LLMResult:
        body = {
            "model": self.model_name,
            "stream": False,
            "think": False,  # skip reasoning traces: faster, lighter
            "format": schema,
            "options": {"temperature": 0.2, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        try:
            response = self._client.post(f"{self.base_url}/api/chat", json=body)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Ollama request failed: {exc}") from exc
        except ValueError as exc:
            raise LLMProviderError("Ollama returned invalid JSON") from exc

        content = (payload.get("message") or {}).get("content")
        try:
            data = json.loads(content)
        except (TypeError, ValueError) as exc:
            raise LLMProviderError("Model output is not valid JSON") from exc
        if not isinstance(data, dict):
            raise LLMProviderError("Model output is not a JSON object")

        return LLMResult(
            data=data,
            provider=self.provider_name,
            model_name=self.model_name,
            usage=LLMUsage(
                input_tokens=int(payload.get("prompt_eval_count") or 0),
                output_tokens=int(payload.get("eval_count") or 0),
                estimated_cost=Decimal(0),
            ),
        )
