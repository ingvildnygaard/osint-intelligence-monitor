"""Polite HTTP client with retries, rate limiting and structured logging."""

from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock
from typing import Any

import httpx

from osint_monitor.config import Settings
from osint_monitor.utils import get_logger

RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass
class FetchResult:
    """Outcome of one HTTP request."""

    response: httpx.Response | None
    error: str | None = None
    latency_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.response is not None and self.response.status_code < 400

    @property
    def status_code(self) -> int | None:
        return self.response.status_code if self.response is not None else None


class HttpClient:
    """Thin httpx wrapper with per-host pacing and bounded retries."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 0.4,
        max_retries: int = 3,
    ) -> None:
        self.settings = settings
        self.min_interval_seconds = min_interval_seconds
        self.max_retries = max_retries
        self._lock = Lock()
        self._last_request: dict[str, float] = {}
        self._client = client or httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(settings.http_timeout_seconds),
            headers={
                "User-Agent": settings.http_user_agent,
                "Accept": "*/*",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _pace(self, host: str) -> None:
        with self._lock:
            last = self._last_request.get(host, 0.0)
            wait = self.min_interval_seconds - (time.monotonic() - last)
            if wait > 0:
                time.sleep(wait)
            self._last_request[host] = time.monotonic()

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> FetchResult:
        """GET a URL, retrying transient failures with exponential backoff."""
        host = httpx.URL(url).host or "unknown"
        last_error: str | None = None
        last_response: httpx.Response | None = None
        started = time.monotonic()

        for attempt in range(self.max_retries + 1):
            self._pace(host)
            try:
                response = self._client.get(url, headers=headers, params=params)
                last_response = response
                if response.status_code not in RETRY_STATUSES:
                    return FetchResult(
                        response=response,
                        latency_ms=int((time.monotonic() - started) * 1000),
                    )
                retry_after = response.headers.get("Retry-After")
                last_error = f"HTTP {response.status_code}"
                if attempt < self.max_retries:
                    delay = self._retry_delay(attempt, retry_after)
                    get_logger(__name__).warning(
                        "http_retry", url=url, status=response.status_code, delay=delay
                    )
                    time.sleep(delay)
            except httpx.HTTPError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    time.sleep(self._retry_delay(attempt, None))

        return FetchResult(
            response=last_response,
            error=last_error,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

    @staticmethod
    def _retry_delay(attempt: int, retry_after: str | None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), 15.0)
            except ValueError:
                pass
        return min(2.0**attempt, 8.0)
