"""Validate the research-source catalog, optionally probing every enabled source.

Usage:
    python scripts/check_sources.py           # schema + URL validation only
    python scripts/check_sources.py --live    # fetch every enabled source (polite)
"""

from __future__ import annotations

import argparse
import time

import feedparser
import httpx

from osint_monitor.config import Settings
from osint_monitor.sources import Source, load_catalog


def validate(source: Source) -> None:
    assert source.url.scheme in {"http", "https"}, source.id
    assert source.poll_interval_minutes >= 15, source.id


def probe(source: Source, settings: Settings) -> tuple[bool, str]:
    headers = {"User-Agent": settings.http_user_agent, "Accept": "*/*", **source.headers}
    url = str(source.probe_url or source.url)
    try:
        response = httpx.get(
            url,
            headers=headers,
            follow_redirects=True,
            timeout=settings.http_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        return False, f"{type(exc).__name__}: {exc}"

    if response.status_code == 429:
        return True, "HTTP 429 rate-limited (reachable)"

    if response.status_code >= 400:
        return False, f"HTTP {response.status_code}"

    if source.type.value in {"rss", "atom"}:
        parsed = feedparser.parse(response.content)
        if parsed.bozo and not parsed.entries:
            return False, "feed parse error"
        return len(parsed.entries) > 0, f"{len(parsed.entries)} entries"

    return True, f"HTTP {response.status_code}, {len(response.content)} bytes"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="fetch every enabled source")
    parser.add_argument(
        "--delay", type=float, default=1.0, help="seconds between live requests (default 1.0)"
    )
    args = parser.parse_args()

    catalog = load_catalog()
    for source in catalog.sources:
        validate(source)

    print(f"catalog: {len(catalog.sources)} sources, {len(catalog.enabled_sources)} enabled")
    if not args.live:
        print("catalog schema and URLs are valid (use --live to fetch)")
        return 0

    settings = Settings()
    failures = 0
    for source in catalog.enabled_sources:
        ok, detail = probe(source, settings)
        print(f"{'OK  ' if ok else 'FAIL'} {source.id:24} {source.type.value:5} {detail}")
        if not ok:
            failures += 1
        time.sleep(max(args.delay, 0.5))

    print(f"\n{len(catalog.enabled_sources) - failures}/{len(catalog.enabled_sources)} reachable")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
