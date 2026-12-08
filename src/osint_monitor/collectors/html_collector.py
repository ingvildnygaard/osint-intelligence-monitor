"""Collector for HTML-only institution and think-tank listing pages."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from osint_monitor.collectors.base import BaseCollector, CollectionResult, make_article
from osint_monitor.database.models import Article
from osint_monitor.utils import canonical_url, get_logger

_NAV_TEXT = {
    "read more",
    "learn more",
    "see more",
    "view all",
    "more",
    "home",
    "menu",
    "search",
    "contact",
    "about us",
    "subscribe",
    "sign in",
    "log in",
    "privacy policy",
    "cookie policy",
}

_DATE_RE = re.compile(
    r"\b(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})\b"
    r"|(\d{4}-\d{2}-\d{2})"
)


class HtmlListingCollector(BaseCollector):
    """Extract candidate publication links from a static HTML listing page."""

    def collect(self) -> CollectionResult:
        log = get_logger(__name__)
        result = CollectionResult(source_id=self.source.id, source_name=self.source.name)
        fetch = self.client.get(str(self.source.url))
        result.http_status = fetch.status_code
        result.latency_ms = fetch.latency_ms
        if fetch.response is None or not fetch.ok:
            result.error = fetch.error or f"HTTP {fetch.status_code}"
            return result

        soup = BeautifulSoup(fetch.response.text, "lxml")
        base_url = str(fetch.response.url)
        host = urlsplit(base_url).netloc

        container = soup.find("main") or soup.find("article") or soup.body or soup
        anchors = container.find_all("a", href=True)

        seen: set[str] = set()
        articles: list[Article] = []
        for anchor in anchors:
            if not isinstance(anchor, str) and anchor.get("href") is None:
                continue
            href = str(anchor.get("href", "")).strip()
            if not href or href.startswith(("#", "mailto:", "javascript:", "tel:")):
                continue
            link = urljoin(base_url, href)
            if urlsplit(link).netloc != host:
                continue
            title = " ".join(anchor.get_text(" ", strip=True).split())
            if len(title) < 25 or len(title) > 240:
                continue
            if title.lower().strip(" .") in _NAV_TEXT:
                continue
            canonical = canonical_url(link)
            if canonical in seen:
                continue
            seen.add(canonical)

            context = anchor.parent.get_text(" ", strip=True) if anchor.parent else title
            summary = context[:600] if context != title else None
            date_match = _DATE_RE.search(context) or _DATE_RE.search(title)
            published = date_match.group(0) if date_match else None

            article = make_article(
                source=self.source,
                title=title,
                url=link,
                catalog=self.catalog,
                summary=summary,
                published_at=published,
                raw_metadata={"collector": "html_listing"},
            )
            if article is not None:
                articles.append(article)
            if len(articles) >= self.settings.collector_max_items_per_source:
                break

        result.articles = articles
        log.info("html_collected", source=self.source.id, entries=len(articles))
        return result
