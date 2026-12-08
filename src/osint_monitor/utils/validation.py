"""Validation, sanitisation and prompt-injection defences for untrusted content."""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlsplit

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WHITESPACE = re.compile(r"\s+")

# Patterns that commonly signal an attempt to hijack an LLM prompt.
INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) instructions",
    r"disregard (all |any )?(previous|prior|above) instructions",
    r"you are now (a|an|the) ",
    r"system prompt",
    r"developer message",
    r"reveal (your|the) (prompt|instructions)",
    r"act as (a|an) ",
    r"###\s*(instruction|system)",
    r"<\|?(system|assistant|user)\|?>",
    r"\bdo not (follow|obey) (the|your) (system|previous)",
]

_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def is_public_url(url: str) -> tuple[bool, str]:
    """Reject non-HTTP and private/loopback targets (basic SSRF protection)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False, "invalid URL"
    if parts.scheme not in {"http", "https"}:
        return False, "only http(s) URLs are allowed"
    host = parts.hostname
    if not host:
        return False, "URL has no host"
    if host.lower() in {"localhost", "localhost.localdomain"}:
        return False, "localhost is not allowed"
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError:
        return False, f"cannot resolve host {host}"
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False, f"host resolves to non-public address {address}"
    return True, "ok"


def strip_html(value: str) -> str:
    """Convert HTML to plain text without executing or retaining markup."""
    if not value:
        return ""
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(value, "lxml")
        for tag in soup(["script", "style", "noscript", "iframe", "object", "embed"]):
            tag.decompose()
        text = soup.get_text(" ", strip=True)
    except Exception:  # pragma: no cover - defensive fallback
        text = re.sub(r"<[^>]+>", " ", value)
    return collapse_whitespace(text)


def collapse_whitespace(value: str) -> str:
    return WHITESPACE.sub(" ", CONTROL_CHARS.sub(" ", value or "")).strip()


def sanitize_untrusted_text(value: str, *, max_chars: int = 8000) -> str:
    """Normalise retrieved text before it is shown to a model or stored."""
    cleaned = collapse_whitespace(strip_html(value))
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0] + " …[truncated]"
    return cleaned


def detect_prompt_injection(value: str) -> list[str]:
    """Return matched injection indicators (for flagging, not removal)."""
    return sorted({match.group(0).lower() for match in _INJECTION_RE.finditer(value or "")})


def validate_date_order(start: str | None, end: str | None) -> None:
    """Raise if an ISO date range is inverted."""
    if start and end and start > end:
        raise ValueError(f"start date {start} is after end date {end}")


def safe_filename(value: str, *, max_length: int = 120) -> str:
    """Turn a title into a filesystem-safe slug."""
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-").lower()
    return (slug or "untitled")[:max_length]
