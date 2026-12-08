"""Scheduler orchestration and CLI tests."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from osint_monitor import cli
from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.repository import Repository
from osint_monitor.intelligence.pipeline import PipelineStats
from osint_monitor.scheduler import daily_scheduler


class FakePipeline:
    """Pipeline double that records run arguments."""

    calls: ClassVar[list[dict[str, Any]]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs

    def run(self, **kwargs: Any) -> PipelineStats:
        FakePipeline.calls.append(kwargs)
        return PipelineStats(
            run_id="test-run",
            started_at="2026-12-07T07:00:00+00:00",
            finished_at="2026-12-07T07:10:00+00:00",
            articles_new=12,
            events_detected=3,
            ai_processed=4,
        )


class FailingPipeline(FakePipeline):
    def run(self, **kwargs: Any) -> PipelineStats:
        raise RuntimeError("collector catastrophe")


class FakeReport:
    def __init__(self, kind: str) -> None:
        self.record = SimpleNamespace(
            id=f"{kind}-2026-12-07",
            markdown_path=f"/tmp/{kind}.md",
            html_path=f"/tmp/{kind}.html",
            pdf_path=f"/tmp/{kind}.pdf",
        )
        self.document = SimpleNamespace(stats={"articles": 10, "events": 2})


class FakeGenerator:
    """Report-generator double with the real call shape."""

    def __init__(self, kind: str) -> None:
        self.kind = kind

    def generate(self, **kwargs: Any) -> FakeReport:
        return FakeReport(self.kind)


def test_run_daily_generates_daily_and_weekly_reports(
    settings: Settings,
    repository: Repository,
    catalog: TopicCatalog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    FakePipeline.calls.clear()
    monkeypatch.setattr(daily_scheduler, "configure_logging", lambda **kwargs: None)
    monkeypatch.setattr(daily_scheduler, "Repository", lambda path: repository)
    monkeypatch.setattr(daily_scheduler, "load_topics", lambda: catalog)
    monkeypatch.setattr(daily_scheduler, "IntelligencePipeline", FakePipeline)
    monkeypatch.setattr(
        daily_scheduler, "DailyReportGenerator", lambda *args: FakeGenerator("daily")
    )
    monkeypatch.setattr(
        daily_scheduler, "WeeklyReportGenerator", lambda *args: FakeGenerator("weekly")
    )

    result = daily_scheduler.run_daily(settings=settings, use_ai=True, web=True, weekly=True)
    assert result.stats.articles_new == 12
    assert result.daily_report["id"] == "daily-2026-12-07"
    assert result.weekly_report is not None
    assert result.weekly_report["id"] == "weekly-2026-12-07"
    assert FakePipeline.calls[-1] == {
        "include_academic": True,
        "include_web_search": True,
        "use_ai": True,
    }


def test_run_daily_still_reports_after_pipeline_failure(
    settings: Settings,
    repository: Repository,
    catalog: TopicCatalog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(daily_scheduler, "configure_logging", lambda **kwargs: None)
    monkeypatch.setattr(daily_scheduler, "Repository", lambda path: repository)
    monkeypatch.setattr(daily_scheduler, "load_topics", lambda: catalog)
    monkeypatch.setattr(daily_scheduler, "IntelligencePipeline", FailingPipeline)
    monkeypatch.setattr(
        daily_scheduler, "DailyReportGenerator", lambda *args: FakeGenerator("daily")
    )
    result = daily_scheduler.run_daily(settings=settings, make_report=True)
    assert result.stats.run_id == "failed"
    assert result.daily_report["id"] == "daily-2026-12-07"


def test_cli_init_and_stats(
    settings: Settings,
    repository: Repository,
    article_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "configure_logging", lambda **kwargs: None)
    assert cli.main(["init"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["sources_synced"] == 59
    assert payload["schema_version"] == 1

    repository.insert_article(article_factory())
    assert cli.main(["stats", "--days", "2"]) == 0
    stats = json.loads(capsys.readouterr().out)
    assert stats["total_articles"] == 1


def test_cli_report(
    settings: Settings,
    repository: Repository,
    article_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repository.insert_article(article_factory())
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "configure_logging", lambda **kwargs: None)
    assert cli.main(["report"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["report_id"].startswith("daily-")
    assert payload["markdown"].endswith(".md")
    assert payload["stats"]["articles"] == 1


def test_cli_ai_check_without_provider(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "configure_logging", lambda **kwargs: None)
    monkeypatch.setattr(
        "osint_monitor.intelligence.ai_provider.build_ai_provider", lambda _settings: None
    )
    assert cli.main(["ai-check"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["enabled"] is False


def test_cli_ai_check_generate_validates_schema(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from osint_monitor.intelligence.schemas import HealthCheckOutput

    class FakeProvider:
        label = "Fake"
        model = "fake-3b"

        def available(self) -> bool:
            return True

        def generate_structured(self, prompt: str, schema: type[Any], **kwargs: Any) -> Any:
            assert schema is HealthCheckOutput
            return schema(status="ok", ready=True, model_family="fake")

    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(cli, "configure_logging", lambda **kwargs: None)
    monkeypatch.setattr(
        "osint_monitor.intelligence.ai_provider.build_ai_provider", lambda _settings: FakeProvider()
    )
    assert cli.main(["ai-check", "--generate"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["sample"]["status"] == "ok"
    assert payload["sample"]["ready"] is True


def test_cli_help_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 0
    assert "usage" in capsys.readouterr().out.lower()
