"""RSS/Atom feed collector."""

from __future__ import annotations

from typing import Any

import feedparser

from osint_monitor.collectors.base import BaseCollector, CollectionResult, make_article
from osint_monitor.database.models import Article
from osint_monitor.utils import canonical_url, get_logger


def _entry_content(entry: Any) -> str:
    content = entry.get("content")
    if isinstance(content, list):
        parts = [str(item.get("value", "")) for item in content if isinstance(item, dict)]
        joined = " ".join(parts).strip()
        if joined:
            return joined
    for key in ("summary", "description"):
        value = entry.get(key)
        if value:
            return str(value)
    return ""


def _entry_link(entry: Any) -> str:
    link = entry.get("link")
    if link:
        return str(link)
    for candidate in entry.get("links", []) or []:
        if isinstance(candidate, dict) and candidate.get("href"):
            return str(candidate["href"])
    return ""


class RssCollector(BaseCollector):
    """Collect and normalise entries from one RSS or Atom feed."""

    def collect(self) -> CollectionResult:
        log = get_logger(__name__)
        result = CollectionResult(source_id=self.source.id, source_name=self.source.name)
        fetch = self.client.get(str(self.source.url))
        result.http_status = fetch.status_code
        result.latency_ms = fetch.latency_ms

        if fetch.response is None or not fetch.ok:
            result.error = fetch.error or f"HTTP {fetch.status_code}"
            log.warning("rss_fetch_failed", source=self.source.id, error=result.error)
            return result

        parsed = feedparser.parse(fetch.response.content)
        entries = parsed.entries[: self.settings.collector_max_items_per_source]
        if not entries and parsed.bozo:
            result.error = f"feed parse error: {parsed.get('bozo_exception', 'unknown')}"
            return result

        seen: set[str] = set()
        articles: list[Article] = []
        for entry in entries:
            title = str(entry.get("title", "")).strip()
            link = _entry_link(entry)
            if not title or not link:
                continue
            canonical = canonical_url(link)
            if canonical in seen:
                continue
            seen.add(canonical)

            published = (
                entry.get("published")
                or entry.get("updated")
                or entry.get("created")
                or entry.get("published_parsed")
                or entry.get("updated_parsed")
            )
            author = entry.get("author") or entry.get("dc_creator")
            tags = entry.get("tags") or []
            tag_names = [
                str(tag.get("term")) for tag in tags if isinstance(tag, dict) and tag.get("term")
            ]

            article = make_article(
                source=self.source,
                title=title,
                url=link,
                catalog=self.catalog,
                summary=entry.get("summary") or entry.get("description"),
                content=_entry_content(entry),
                published_at=published,
                author=str(author) if author else None,
                raw_metadata={
                    "feed_title": parsed.feed.get("title", ""),
                    "tags": tag_names,
                    "entry_id": entry.get("id"),
                },
                max_content_chars=self.settings.web_extraction_max_chars,
            )
            if article is not None:
                articles.append(article)

        result.articles = articles
        log.info("rss_collected", source=self.source.id, entries=len(articles))
        return result
