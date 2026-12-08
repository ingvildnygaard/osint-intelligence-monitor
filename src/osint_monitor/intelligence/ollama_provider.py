"""Local Ollama inference provider (default AI backend)."""

from __future__ import annotations

import json
import time
from typing import Any, TypeVar, cast

import httpx
from pydantic import BaseModel

from osint_monitor.config import Settings
from osint_monitor.intelligence.ai_provider import (
    AIProvider,
    AIResponse,
    AISchemaError,
    AIUnavailable,
    parse_structured,
)

T = TypeVar("T", bound=BaseModel)


class OllamaProvider(AIProvider):
    """Talks to a local Ollama server over its HTTP API."""

    id = "ollama"
    label = "Ollama (local)"

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings)
        self.base_url = settings.ollama_base_url.rstrip("/")

    @property
    def model(self) -> str:
        return self.settings.ollama_model

    def available(self) -> bool:
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=5.0)
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    def list_models(self) -> list[str]:
        try:
            response = httpx.get(f"{self.base_url}/api/tags", timeout=10.0)
            response.raise_for_status()
        except httpx.HTTPError:
            return []
        payload = response.json()
        return [str(item.get("name", "")) for item in payload.get("models", [])]

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AIResponse:
        return self._generate(
            prompt,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
            format_value=None,
        )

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
        """Use Ollama's JSON-schema constrained decoding, then validate."""
        schema_dict = schema.model_json_schema()
        instruction = (
            prompt + "\n\nReturn exactly one JSON object matching the enforced schema. "
            "Do not add markdown or commentary."
        )
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            response = self._generate(
                instruction if attempt == 0 else instruction + " Return valid JSON only.",
                system=system,
                temperature=temperature,
                max_tokens=max_tokens,
                format_value=schema_dict,
            )
            try:
                return parse_structured(response.text, schema)
            except (AISchemaError, ValueError) as exc:
                last_error = exc
        raise AISchemaError(f"model output did not match {schema.__name__}: {last_error}")

    def _generate(
        self,
        prompt: str,
        *,
        system: str | None,
        temperature: float | None,
        max_tokens: int | None = None,
        format_value: dict[str, Any] | None,
    ) -> AIResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": (
                    temperature if temperature is not None else self.settings.ai_temperature
                ),
                "num_ctx": self.settings.ai_num_ctx,
                "num_predict": max_tokens or 900,
            },
        }
        if system:
            payload["system"] = system
        if format_value is not None:
            payload["format"] = format_value
        else:
            payload["format"] = "json"

        started = time.monotonic()
        try:
            response = httpx.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.settings.ollama_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise AIUnavailable(f"Ollama is unreachable at {self.base_url}: {exc}") from exc

        if response.status_code == 404:
            raise AIUnavailable(
                f"model {self.model!r} is not installed; run: ollama pull {self.model}"
            )
        if response.status_code >= 400:
            raise AIUnavailable(
                f"Ollama returned HTTP {response.status_code}: {response.text[:200]}"
            )

        try:
            data = cast(dict[str, Any], response.json())
        except json.JSONDecodeError as exc:
            raise AIUnavailable("Ollama returned non-JSON response") from exc
        text = str(data.get("response", "")).strip()
        if not text:
            raise AIUnavailable("Ollama returned an empty response")
        return AIResponse(
            text=text,
            model=str(data.get("model", self.model)),
            latency_ms=int((time.monotonic() - started) * 1000),
            raw=data,
        )
