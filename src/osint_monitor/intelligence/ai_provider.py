"""AI provider abstraction, errors and a structured-output helper."""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from osint_monitor.config import Settings

T = TypeVar("T", bound=BaseModel)


class AIError(RuntimeError):
    """Base class for AI failures."""


class AIUnavailable(AIError):
    """No local model server is reachable."""


class AISchemaError(AIError):
    """The model returned output that does not satisfy the schema."""


@dataclass
class AIResponse:
    """Raw provider response."""

    text: str
    model: str
    latency_ms: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


class AIProvider(ABC):
    """Interface implemented by local and optional cloud providers."""

    id: str = "base"
    label: str = "Base"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    @abstractmethod
    def model(self) -> str:
        """Model identifier used for inference."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AIResponse:
        """Generate free-form text."""

    def available(self) -> bool:
        """Whether the provider is reachable and configured."""
        return True

    def generate_structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        retries: int = 1,
    ) -> T:
        """Generate and validate a structured object, retrying once on bad JSON."""
        schema_json = json.dumps(schema.model_json_schema())
        instruction = (
            prompt
            + "\n\nReturn one JSON object that validates against this JSON Schema:\n"
            + schema_json
        )
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            response = self.generate(
                instruction if attempt == 0 else instruction + "\nReturn valid JSON only.",
                system=system,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                return parse_structured(response.text, schema)
            except (AISchemaError, ValidationError) as exc:
                last_error = exc
        raise AISchemaError(f"model output did not match {schema.__name__}: {last_error}")


def parse_structured(text: str, schema: type[T]) -> T:  # noqa: UP047
    """Extract the first JSON object from model text and validate it."""
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```(?:json)?\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate)
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AISchemaError("no JSON object found in model output")
    payload = candidate[start : end + 1]
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise AISchemaError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AISchemaError("model output JSON is not an object")
    return schema.model_validate(data)


class OpenAICompatibleProvider(AIProvider):
    """Optional cloud provider for any OpenAI-compatible endpoint.

    Never required: the platform defaults to local Ollama. Credentials only come
    from the environment and are never logged or persisted by the application.
    """

    id = "openai-compatible"
    label = "OpenAI-compatible (optional)"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.base_url = (settings.cloud_ai_base_url or "").rstrip("/")
        self.api_key = settings.cloud_ai_api_key or ""
        self._model = settings.cloud_ai_model or ""

    @property
    def model(self) -> str:
        return self._model

    def available(self) -> bool:
        return bool(self.base_url and self.api_key and self._model)

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AIResponse:
        if not self.available():
            raise AIUnavailable("cloud provider is not fully configured")
        started = time.monotonic()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self._model,
                    "messages": messages,
                    "temperature": temperature or self.settings.ai_temperature,
                    "max_tokens": max_tokens or 1200,
                },
                timeout=self.settings.ollama_timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AIUnavailable(f"cloud inference failed: {exc}") from exc
        payload = response.json()
        try:
            text = str(payload["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise AIUnavailable("unexpected cloud response shape") from exc
        return AIResponse(
            text=text,
            model=self._model,
            latency_ms=int((time.monotonic() - started) * 1000),
            raw=payload,
        )


def build_ai_provider(settings: Settings) -> AIProvider | None:
    """Return the configured provider: cloud only if explicitly set, else Ollama."""
    if not settings.ai_enabled:
        return None
    if settings.cloud_ai_base_url and settings.cloud_ai_api_key and settings.cloud_ai_model:
        provider = OpenAICompatibleProvider(settings)
        if provider.available():
            return provider
    from osint_monitor.intelligence.ollama_provider import OllamaProvider

    return OllamaProvider(settings)
