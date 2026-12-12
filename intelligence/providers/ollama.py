"""Local Ollama provider: free, private, no API keys."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Self

import httpx

from intelligence.providers.base import LLMProviderError, LLMResult, LLMUsage

DEFAULT_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen3:4b"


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

    def embed(self, texts: list[str], *, model: str) -> list[list[float]]:
        """Embed ``texts`` with an Ollama embedding model (one vector each)."""
        try:
            response = self._client.post(
                f"{self.base_url}/api/embed",
                json={"model": model, "input": texts, "truncate": True},
            )
            response.raise_for_status()
            vectors = response.json()["embeddings"]
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Ollama embedding failed: {exc}") from exc
        except (ValueError, KeyError) as exc:
            raise LLMProviderError("Ollama returned an invalid embedding") from exc
        if len(vectors) != len(texts):
            raise LLMProviderError("Ollama returned the wrong number of embeddings")
        return vectors


class OllamaServer:
    """Start ``ollama serve`` on demand and stop it afterwards.

    If a server already answers, it is left alone (and never stopped). Only a
    process started here is terminated on exit, so Ollama uses no resources
    outside the radar's own runs.
    """

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        startup_timeout: float = 30.0,
        executable: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.startup_timeout = startup_timeout
        self.executable = executable or shutil.which("ollama")
        self._process: subprocess.Popen | None = None

    def _is_up(self) -> bool:
        try:
            return httpx.get(f"{self.base_url}/api/version", timeout=2.0).is_success
        except httpx.HTTPError:
            return False

    def start(self) -> bool:
        """Ensure a server is reachable. Returns False if it cannot be started."""
        if self._is_up():
            return True
        if self.executable is None:
            return False
        self._process = subprocess.Popen(
            [self.executable, "serve"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                break
            if self._is_up():
                return True
            time.sleep(0.5)
        self.stop()
        return False

    def stop(self) -> None:
        process, self._process = self._process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.stop()


class SharedOllama:
    """One Ollama server shared by a long-running process (the API).

    Starts the server on first use, serializes generations (one local model,
    one request at a time) and stops a server it started after
    ``idle_seconds`` without use, so Ollama only consumes resources while the
    app is actually summarizing.
    """

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_MODEL,
        idle_seconds: float = 120.0,
        server: OllamaServer | None = None,
    ) -> None:
        self.model_name = model_name
        self.idle_seconds = idle_seconds
        self._server = server or OllamaServer()
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None

    @contextmanager
    def provider(self) -> Iterator[OllamaProvider]:
        """Yield a ready provider or raise ``LLMProviderError``."""
        with self._lock:
            self._cancel_timer()
            try:
                if not self._server.start():
                    raise LLMProviderError(
                        "No se pudo arrancar Ollama. ¿Está instalado (brew install ollama)?"
                    )
                provider = OllamaProvider(model_name=self.model_name)
                try:
                    if not provider.is_available():
                        raise LLMProviderError(
                            f"El modelo {self.model_name} no está instalado "
                            f"(ollama pull {self.model_name})."
                        )
                    yield provider
                finally:
                    provider.close()
            finally:
                self._schedule_stop()

    def shutdown(self) -> None:
        with self._lock:
            self._cancel_timer()
            self._server.stop()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule_stop(self) -> None:
        self._timer = threading.Timer(self.idle_seconds, self._stop_if_idle)
        self._timer.daemon = True
        self._timer.start()

    def _stop_if_idle(self) -> None:
        if self._lock.acquire(blocking=False):
            try:
                self._timer = None
                self._server.stop()
            finally:
                self._lock.release()
