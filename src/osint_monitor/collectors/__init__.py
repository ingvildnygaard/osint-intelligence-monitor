"""Collection layer."""

from osint_monitor.collectors.academic_collector import AcademicCollector
from osint_monitor.collectors.base import CollectionResult, make_article
from osint_monitor.collectors.government_collector import GovernmentCollector
from osint_monitor.collectors.health import SourceHealthChecker
from osint_monitor.collectors.html_collector import HtmlListingCollector
from osint_monitor.collectors.http import HttpClient
from osint_monitor.collectors.institutional_collector import InstitutionalCollector
from osint_monitor.collectors.news_collector import NewsCollector
from osint_monitor.collectors.registry import (
    CollectorOrchestrator,
    build_collector,
    collect_all,
)
from osint_monitor.collectors.rss_collector import RssCollector

__all__ = [
    "AcademicCollector",
    "CollectionResult",
    "CollectorOrchestrator",
    "GovernmentCollector",
    "HtmlListingCollector",
    "HttpClient",
    "InstitutionalCollector",
    "NewsCollector",
    "RssCollector",
    "SourceHealthChecker",
    "build_collector",
    "collect_all",
    "make_article",
]
