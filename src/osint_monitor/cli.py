"""Command-line interface for the OSINT intelligence platform.

Examples::

    python -m osint_monitor.cli init
    python -m osint_monitor.cli collect --no-ai
    python -m osint_monitor.cli report --weekly
    python -m osint_monitor.cli dashboard
    python -m osint_monitor.cli health
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from osint_monitor import __version__
from osint_monitor.config import Settings, load_topics
from osint_monitor.database.repository import Repository
from osint_monitor.research.source_registry import build_registry
from osint_monitor.sources import load_catalog
from osint_monitor.utils import configure_logging, to_iso, utcnow


def _settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    configure_logging(
        level=settings.log_level,
        json_logs=settings.log_json,
        log_file=settings.logs_dir / "cli.log",
    )
    return settings


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, default=str))


def cmd_init(args: argparse.Namespace) -> int:
    settings = _settings()
    repository = Repository(settings.database_path)
    version = repository.initialize()
    catalog = load_catalog()
    synced = repository.sync_sources(build_registry(catalog))
    _print(
        {
            "database": str(settings.database_path),
            "schema_version": version,
            "sources_synced": synced,
            "sources_total": len(catalog.sources),
            "sources_enabled": len(catalog.enabled_sources),
        }
    )
    return 0


def cmd_collect(args: argparse.Namespace) -> int:
    from osint_monitor.intelligence.pipeline import IntelligencePipeline

    settings = _settings()
    pipeline = IntelligencePipeline(settings)
    stats = pipeline.run(
        include_academic=not args.no_academic,
        include_web_search=args.web,
        use_ai=not args.no_ai,
        ai_max_articles=args.ai_max_articles,
        ai_max_events=args.ai_max_events,
        max_sources=args.max_sources,
    )
    _print(stats.as_dict())
    return 0 if not stats.errors else 1


def cmd_report(args: argparse.Namespace) -> int:
    from osint_monitor.reporting.daily_report import DailyReportGenerator
    from osint_monitor.reporting.weekly_report import WeeklyReportGenerator

    settings = _settings()
    repository = Repository(settings.database_path)
    repository.initialize()
    catalog = load_topics()
    generator = (
        WeeklyReportGenerator(settings, repository, catalog)
        if args.weekly
        else DailyReportGenerator(settings, repository, catalog)
    )
    bundle = generator.generate(hours=args.hours)
    _print(
        {
            "report_id": bundle.record.id,
            "markdown": bundle.record.markdown_path,
            "html": bundle.record.html_path,
            "pdf": bundle.record.pdf_path,
            "stats": bundle.document.stats,
        }
    )
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    import subprocess

    app_path = Path(__file__).resolve().parent / "dashboard" / "app.py"
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path),
        "--server.port",
        str(args.port),
        "--server.address",
        args.address,
    ]
    if args.headless:
        command.extend(["--server.headless", "true"])
    return subprocess.call(command)


def cmd_health(args: argparse.Namespace) -> int:
    from osint_monitor.collectors.health import SourceHealthChecker

    settings = _settings()
    repository = Repository(settings.database_path)
    repository.initialize()
    catalog = load_catalog()
    checker = SourceHealthChecker(settings)
    try:
        sources = catalog.enabled_sources if not args.all else catalog.sources
        results = checker.check_all(sources, repository)
    finally:
        checker.close()
    counts: dict[str, int] = {}
    for result in results:
        counts[result.status] = counts.get(result.status, 0) + 1
    _print(
        {
            "checked": len(results),
            "status_counts": counts,
            "failures": [
                {"source_id": item.source_id, "status": item.status, "error": item.error}
                for item in results
                if item.status not in {"ok", "rate_limited"}
            ],
        }
    )
    return 0 if counts.get("error", 0) == 0 else 1


def cmd_stats(args: argparse.Namespace) -> int:
    settings = _settings()
    repository = Repository(settings.database_path)
    repository.initialize()
    from datetime import timedelta

    stats = repository.stats(since=to_iso(utcnow() - timedelta(days=args.days)))
    _print(
        {
            **stats,
            "database": str(settings.database_path),
            "reports": len(repository.list_reports(limit=1000)),
            "pipeline_runs": len(repository.list_pipeline_runs(limit=1000)),
        }
    )
    return 0


def cmd_ai_check(args: argparse.Namespace) -> int:
    from osint_monitor.intelligence.ai_provider import build_ai_provider

    settings = _settings()
    provider = build_ai_provider(settings)
    if provider is None:
        _print({"enabled": False, "reason": "AI disabled in settings"})
        return 1
    available = provider.available()
    payload: dict[str, Any] = {
        "provider": provider.label,
        "model": provider.model,
        "available": available,
    }
    if available and args.generate:
        from osint_monitor.intelligence.schemas import HealthCheckOutput

        started = time.monotonic()
        try:
            result = provider.generate_structured(
                "You are a local model health check. Return status 'ok', ready true, "
                "and model_family set to the model family you are based on.",
                HealthCheckOutput,
                max_tokens=200,
            )
        except Exception as exc:  # AIError or validation failure
            payload["available"] = False
            payload["error"] = f"{type(exc).__name__}: {exc}"
            _print(payload)
            return 1
        payload["sample"] = result.model_dump()
        payload["latency_ms"] = int((time.monotonic() - started) * 1000)
    _print(payload)
    return 0 if available else 1


def cmd_verify(args: argparse.Namespace) -> int:
    settings = _settings()
    summary: dict[str, Any] = {
        "version": __version__,
        "environment": settings.environment,
        "ollama_base_url": settings.ollama_base_url,
        "ollama_model": settings.ollama_model,
        "project_root": str(settings.config_dir.parent),
    }
    if args.check_sources:
        catalog = load_catalog()
        summary["sources_total"] = len(catalog.sources)
        summary["sources_enabled"] = len(catalog.enabled_sources)
    _print(summary)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="osint", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--check-sources",
        action="store_true",
        help="validate the configured source catalog (legacy verify mode)",
    )
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="initialise database and source registry")
    init_parser.set_defaults(func=cmd_init)

    collect_parser = subparsers.add_parser("collect", help="run collection and analysis")
    collect_parser.add_argument("--no-ai", action="store_true", help="skip AI inference")
    collect_parser.add_argument("--web", action="store_true", help="add live web search")
    collect_parser.add_argument("--no-academic", action="store_true")
    collect_parser.add_argument("--ai-max-articles", type=int, default=None)
    collect_parser.add_argument("--ai-max-events", type=int, default=None)
    collect_parser.add_argument("--max-sources", type=int, default=None)
    collect_parser.set_defaults(func=cmd_collect)

    report_parser = subparsers.add_parser("report", help="generate a daily or weekly report")
    report_parser.add_argument("--weekly", action="store_true")
    report_parser.add_argument("--hours", type=int, default=None)
    report_parser.set_defaults(func=cmd_report)

    dashboard_parser = subparsers.add_parser("dashboard", help="launch the Streamlit dashboard")
    dashboard_parser.add_argument("--port", type=int, default=8501)
    dashboard_parser.add_argument("--address", default="127.0.0.1")
    dashboard_parser.add_argument("--headless", action="store_true")
    dashboard_parser.set_defaults(func=cmd_dashboard)

    health_parser = subparsers.add_parser("health", help="probe source reachability")
    health_parser.add_argument("--all", action="store_true", help="include disabled sources")
    health_parser.set_defaults(func=cmd_health)

    stats_parser = subparsers.add_parser("stats", help="print database statistics")
    stats_parser.add_argument("--days", type=int, default=7)
    stats_parser.set_defaults(func=cmd_stats)

    ai_parser = subparsers.add_parser("ai-check", help="check the configured AI provider")
    ai_parser.add_argument("--generate", action="store_true", help="run a tiny generation test")
    ai_parser.set_defaults(func=cmd_ai_check)

    verify_parser = subparsers.add_parser("verify", help="environment sanity check")
    verify_parser.add_argument("--check-sources", action="store_true")
    verify_parser.set_defaults(func=cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        # Legacy behaviour: ``osint-verify --check-sources`` prints a summary.
        if args.check_sources:
            return cmd_verify(args)
        parser.print_help()
        return 0
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
