"""Deduplication helpers: canonical URLs, content hashes and title similarity."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "gclid",
    "fbclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "source",
    "cmpid",
    "at_medium",
    "at_campaign",
    "output",
    "fb_action_ids",
    "fb_action_types",
    "fb_ref",
    "fb_source",
}

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9'-]*")


def canonical_url(url: str) -> str:
    """Normalise a URL for equality checks without changing its meaning."""
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    scheme = (parts.scheme or "https").lower()
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    if (scheme == "http" and netloc.endswith(":80")) or (
        scheme == "https" and netloc.endswith(":443")
    ):
        netloc = netloc.rsplit(":", 1)[0]
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    query_pairs = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=False)
        if key.lower() not in TRACKING_PARAMS and not key.lower().startswith("utm_")
    ]
    query_pairs.sort()
    query = urlencode(query_pairs)
    return urlunsplit((scheme, netloc, path, query, ""))


def normalise_title(title: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace."""
    lowered = (title or "").lower()
    lowered = re.sub(r"&[a-z]+;|&#\d+;", " ", lowered)
    return " ".join(_WORD_RE.findall(lowered))


def title_tokens(title: str) -> set[str]:
    """Content-bearing tokens used for similarity."""
    stop = {
        "the",
        "a",
        "an",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "at",
        "by",
        "with",
        "from",
        "as",
        "is",
        "are",
        "be",
        "this",
        "that",
        "its",
        "it",
        "after",
        "over",
        "into",
        "than",
        "new",
        "says",
        "said",
        "amid",
        "about",
    }
    return {
        token for token in normalise_title(title).split() if token not in stop and len(token) > 2
    }


def jaccard(left: set[str], right: set[str]) -> float:
    """Jaccard similarity of two token sets."""
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def content_hash(*parts: str) -> str:
    """Stable SHA-256 hash of the given parts."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update((part or "").strip().lower().encode("utf-8", "ignore"))
        digest.update(b"\x00")
    return digest.hexdigest()


def article_id(*parts: str) -> str:
    """Deterministic, collision-resistant id for an article."""
    return content_hash(*parts)[:32]


@dataclass(frozen=True)
class DedupeResult:
    kept: list[dict[str, object]]
    duplicates: list[tuple[dict[str, object], str]]


def deduplicate(
    items: list[dict[str, object]],
    *,
    url_key: str = "url",
    title_key: str = "title",
    similarity_threshold: float = 0.86,
) -> DedupeResult:
    """Remove duplicate items by canonical URL and near-duplicate title."""
    kept: list[dict[str, object]] = []
    duplicates: list[tuple[dict[str, object], str]] = []
    seen_urls: set[str] = set()
    seen_titles: list[tuple[set[str], dict[str, object]]] = []

    for item in items:
        raw_url = str(item.get(url_key) or "")
        canonical = canonical_url(raw_url)
        if canonical and canonical in seen_urls:
            duplicates.append((item, "canonical_url"))
            continue

        tokens = title_tokens(str(item.get(title_key) or ""))
        matched: dict[str, object] | None = None
        for prior_tokens, prior_item in seen_titles:
            if jaccard(tokens, prior_tokens) >= similarity_threshold:
                matched = prior_item
                break
        if matched is not None:
            duplicates.append((item, "title_similarity"))
            continue

        seen_urls.add(canonical)
        seen_titles.append((tokens, item))
        kept.append(item)

    return DedupeResult(kept=kept, duplicates=duplicates)
