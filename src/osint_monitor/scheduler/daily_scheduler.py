"""Daily scheduler: collect, analyse, generate reports and archive them."""

from __future__ import annotations

import argparse
import signal
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from osint_monitor.config import Settings, load_topics
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.pipeline import IntelligencePipeline, PipelineStats
from osint_monitor.reporting.daily_report import DailyReportGenerator
from osint_monitor.reporting.weekly_report import WeeklyReportGenerator
from osint_monitor.utils import configure_logging, get_logger


@dataclass
class SchedulerResult:
    stats: PipelineStats
    daily_report: dict[str, Any]
    weekly_report: dict[str, Any] | None = None


def run_daily(
    *,
    settings: Settings | None = None,
    use_ai: bool = True,
    web: bool = False,
    include_academic: bool = True,
    make_report: bool = True,
    weekly: bool = False,
) -> SchedulerResult:
    """Run one collection/analysis cycle and archive the report."""
    settings = settings or Settings()
    configure_logging(
        level=settings.log_level,
        json_logs=settings.log_json,
        log_file=settings.logs_dir / "scheduler.log",
    )
    log = get_logger(__name__)
    catalog = load_topics()
    repository = Repository(settings.database_path)
    repository.initialize()

    log.info("scheduler_cycle_start", ai=use_ai, web=web)
    pipeline = IntelligencePipeline(settings, repository=repository, catalog=catalog)
    stats: PipelineStats | None = None
    try:
        stats = pipeline.run(
            include_academic=include_academic,
            include_web_search=web,
            use_ai=use_ai,
        )
    except Exception:
        # A report can still be generated from previously collected data.
        log.exception("scheduler_pipeline_failed")

    result = SchedulerResult(
        stats=stats or PipelineStats(run_id="failed", started_at="", finished_at=""),
        daily_report={},
    )
    if make_report:
        report = DailyReportGenerator(settings, repository, catalog).generate()
        result.daily_report = {
            "id": report.record.id,
            "markdown": report.record.markdown_path,
            "html": report.record.html_path,
            "pdf": report.record.pdf_path,
            "articles": report.document.stats.get("articles", 0),
            "events": report.document.stats.get("events", 0),
        }
        log.info("daily_report_generated", report_id=report.record.id)
        if weekly or datetime.now().weekday() == 0:
            weekly_report = WeeklyReportGenerator(settings, repository, catalog).generate()
            result.weekly_report = {
                "id": weekly_report.record.id,
                "markdown": weekly_report.record.markdown_path,
                "html": weekly_report.record.html_path,
                "pdf": weekly_report.record.pdf_path,
            }
            log.info("weekly_report_generated", report_id=weekly_report.record.id)
    return result


def run_forever(interval_hours: float = 24.0, **kwargs: Any) -> None:
    """Run immediately and then every ``interval_hours`` until interrupted."""
    stop = False

    def _handle(signum: int, frame: object) -> None:
        nonlocal stop
        stop = True
        get_logger(__name__).info("scheduler_stopping", signal=signum)

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    while not stop:
        run_daily(**kwargs)
        deadline = time.monotonic() + interval_hours * 3600
        while not stop and time.monotonic() < deadline:
            time.sleep(min(30.0, max(0.0, deadline - time.monotonic())))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-now", action="store_true", help="run one cycle and exit")
    parser.add_argument("--loop", action="store_true", help="run continuously")
    parser.add_argument("--interval-hours", type=float, default=24.0)
    parser.add_argument("--no-ai", action="store_true", help="disable AI inference")
    parser.add_argument("--web", action="store_true", help="add live web search collection")
    parser.add_argument("--no-academic", action="store_true")
    parser.add_argument("--no-report", action="store_true")
    parser.add_argument("--weekly", action="store_true", help="force a weekly report")
    args = parser.parse_args(argv)

    kwargs = {
        "use_ai": not args.no_ai,
        "web": args.web,
        "include_academic": not args.no_academic,
        "make_report": not args.no_report,
        "weekly": args.weekly,
    }
    if args.loop:
        run_forever(interval_hours=args.interval_hours, **kwargs)
        return 0

    result = run_daily(**kwargs)
    print(result.stats.as_dict())
    if result.daily_report:
        print(result.daily_report)
    if result.weekly_report:
        print(result.weekly_report)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
