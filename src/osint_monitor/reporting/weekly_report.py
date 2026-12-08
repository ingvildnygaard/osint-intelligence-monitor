"""Weekly intelligence report generation."""

from __future__ import annotations

from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.repository import Repository
from osint_monitor.reporting.daily_report import ReportBundle, ReportGenerator


class WeeklyReportGenerator(ReportGenerator):
    """Seven-day assessment built on the same evidence pipeline as the daily brief."""

    kind = "weekly"
    hours = 24 * 7


def generate_weekly_report(
    settings: Settings, repository: Repository, catalog: TopicCatalog
) -> ReportBundle:
    return WeeklyReportGenerator(settings, repository, catalog).generate()
