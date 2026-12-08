"""Permitted article text extraction with robots.txt enforcement."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from bs4.element import Tag

from osint_monitor.collectors.http import HttpClient
from osint_monitor.config import Settings
from osint_monitor.utils import (
    get_logger,
    is_public_url,
    parse_datetime,
    sanitize_untrusted_text,
    to_iso,
)

REMOVE_TAGS = ["script", "style", "noscript", "iframe", "object", "embed", "form", "svg"]
BOILERPLATE_TAGS = ["nav", "header", "footer", "aside"]


@dataclass
class ExtractedArticle:
    """Publicly available article text and metadata."""

    url: str
    title: str | None = None
    text: str = ""
    author: str | None = None
    published_at: str | None = None
    word_count: int = 0
    error: str | None = None
    blocked_by_robots: bool = False


class RobotsPolicy:
    """Cached robots.txt checks (we obey the site's rules)."""

    def __init__(self, client: HttpClient) -> None:
        self.client = client
        self._cache: dict[str, RobotFileParser] = {}

    def _parser(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host in self._cache:
            return self._cache[host]
        parser: RobotFileParser | None = None
        try:
            fetch = self.client.get(f"{host}/robots.txt", headers={"Accept": "text/plain"})
            if fetch.response is not None and fetch.response.status_code in {401, 403}:
                parser = RobotFileParser()
                parser.parse(["User-agent: *", "Disallow: /"])
            elif fetch.response is not None and fetch.response.status_code < 400:
                parser = RobotFileParser()
                parser.parse(fetch.response.text.splitlines())
        except Exception:
            parser = None
        self._cache[host] = parser if parser is not None else RobotFileParser()
        if parser is None:
            self._cache[host].parse(["User-agent: *", "Allow: /"])
        return self._cache[host]

    def allowed(self, url: str) -> bool:
        parser = self._parser(url)
        return parser.can_fetch("OSINT-Intel-Platform", url) if parser else True


class ArticleExtractor:
    """Download and extract the main public text of a single article."""

    def __init__(
        self,
        settings: Settings,
        *,
        client: HttpClient | None = None,
        robots: RobotsPolicy | None = None,
    ) -> None:
        self.settings = settings
        self.client = client or HttpClient(settings)
        self._owns_client = client is None
        self.robots = robots or RobotsPolicy(self.client)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def extract(self, url: str) -> ExtractedArticle:
        result = ExtractedArticle(url=url)
        if not self.settings.web_extraction_enabled:
            result.error = "web extraction disabled in settings"
            return result
        public, reason = is_public_url(url)
        if not public:
            result.error = f"refused: {reason}"
            return result
        if not self.robots.allowed(url):
            result.error = "blocked by robots.txt"
            result.blocked_by_robots = True
            return result

        fetch = self.client.get(url, headers={"Accept": "text/html,application/xhtml+xml"})
        if fetch.response is None or not fetch.ok:
            result.error = fetch.error or f"HTTP {fetch.status_code}"
            return result
        content_type = fetch.response.headers.get("content-type", "")
        if "html" not in content_type:
            result.error = f"unsupported content type: {content_type}"
            return result

        soup = BeautifulSoup(fetch.response.text, "lxml")
        result.title = _extract_title(soup)
        result.author = _extract_author(soup)
        result.published_at = _extract_published(soup)

        for tag in soup(REMOVE_TAGS):
            tag.decompose()
        for tag in soup(BOILERPLATE_TAGS):
            tag.decompose()

        container = _best_container(soup)
        paragraphs = [
            sanitize_untrusted_text(paragraph.get_text(" ", strip=True), max_chars=3000)
            for paragraph in container.find_all("p")
        ]
        text = "\n\n".join(paragraph for paragraph in paragraphs if len(paragraph) > 40)
        text = text[: self.settings.web_extraction_max_chars]
        result.text = text
        result.word_count = len(text.split())
        if result.word_count < 80:
            result.error = "insufficient public article text (possible paywall or scripted page)"
        get_logger(__name__).info(
            "article_extracted", url=url, words=result.word_count, error=result.error
        )
        return result


def _extract_title(soup: BeautifulSoup) -> str | None:
    for selector in (
        'meta[property="og:title"]',
        'meta[name="twitter:title"]',
    ):
        tag = soup.select_one(selector)
        if tag and tag.get("content"):
            return sanitize_untrusted_text(str(tag["content"]), max_chars=400)
    heading = soup.find("h1")
    if heading:
        text = sanitize_untrusted_text(heading.get_text(" ", strip=True), max_chars=400)
        if text:
            return text
    if soup.title and soup.title.string:
        return sanitize_untrusted_text(str(soup.title.string), max_chars=400)
    return None


def _extract_author(soup: BeautifulSoup) -> str | None:
    for selector in (
        'meta[name="author"]',
        'meta[property="article:author"]',
        'meta[name="byl"]',
    ):
        tag = soup.select_one(selector)
        if tag and tag.get("content"):
            return sanitize_untrusted_text(str(tag["content"]), max_chars=200)
    return None


def _extract_published(soup: BeautifulSoup) -> str | None:
    for selector in (
        'meta[property="article:published_time"]',
        'meta[name="date"]',
        'meta[name="pubdate"]',
        'meta[itemprop="datePublished"]',
    ):
        tag = soup.select_one(selector)
        if tag and tag.get("content"):
            parsed = parse_datetime(str(tag["content"]))
            if parsed:
                return to_iso(parsed)
    time_tag = soup.find("time")
    if time_tag and time_tag.get("datetime"):
        parsed = parse_datetime(str(time_tag["datetime"]))
        if parsed:
            return to_iso(parsed)
    return None


def _best_container(soup: BeautifulSoup) -> Tag:
    """Pick the element with the most paragraph text."""
    candidates: list[Tag | None] = [soup.find("article"), soup.find("main")]
    candidates.extend(soup.find_all(["div", "section"]))
    best: Tag = soup.body or soup
    best_score = 0
    for candidate in candidates:
        if candidate is None:
            continue
        text = " ".join(p.get_text(" ", strip=True) for p in candidate.find_all("p"))
        score = len(text)
        if score > best_score:
            best = candidate
            best_score = score
    return best


_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
