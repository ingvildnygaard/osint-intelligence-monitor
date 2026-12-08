"""Daily intelligence report generation from collected data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from osint_monitor.config import Settings, TopicCatalog
from osint_monitor.database.models import (
    Article,
    EventRecord,
    ReportRecord,
)
from osint_monitor.database.repository import Repository
from osint_monitor.reporting.report_export import ReportExporter
from osint_monitor.reporting.report_templates import (
    ReportDocument,
    bullet_list,
    format_stats_table,
    label_block,
    source_link,
)
from osint_monitor.utils import to_iso, utcnow

MAX_DETAILED_EVENTS = 8


@dataclass
class ReportBundle:
    """A generated report plus its persisted archive metadata."""

    document: ReportDocument
    record: ReportRecord
    paths: dict[str, str] = field(default_factory=dict)


class ReportGenerator:
    """Build a structured report from articles, events and stored analyses."""

    kind = "daily"
    hours = 24

    def __init__(
        self,
        settings: Settings,
        repository: Repository,
        catalog: TopicCatalog,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.catalog = catalog
        self.exporter = ReportExporter(settings)

    def generate(
        self,
        *,
        report_date: datetime | None = None,
        hours: int | None = None,
    ) -> ReportBundle:
        end = report_date or utcnow()
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        window_hours = hours or self.hours
        since = to_iso(end - timedelta(hours=window_hours))
        until = to_iso(end)

        articles = self.repository.list_articles(
            since=since, until=until, limit=3000, include_demo=False
        )
        events = self.repository.list_events(since=since, until=until, limit=60, include_demo=False)
        analyses = {
            (analysis.event_id, analysis.kind): analysis
            for analysis in self.repository.list_analyses(kind=None, limit=500)
        }
        stats = {
            "articles": len(articles),
            "events": len(events),
            "sources": len({article.source_id for article in articles}),
            "topics": len({topic for article in articles for topic in article.topics}),
            "window_hours": window_hours,
        }

        date_label = end.date().isoformat()
        report_id = f"{self.kind}-{date_label}"
        title = self._title(date_label)
        markdown = self._render(
            title=title,
            date_label=date_label,
            since=since,
            until=until,
            articles=articles,
            events=events,
            analyses=analyses,
            stats=stats,
        )
        document = ReportDocument(
            report_id=report_id,
            title=title,
            report_date=date_label,
            markdown=markdown,
            stats=stats,
        )
        paths = self.exporter.export(document, kind=self.kind)
        record = ReportRecord(
            id=report_id,
            report_date=date_label,
            kind="daily" if self.kind == "daily" else "weekly",
            title=title,
            markdown_path=paths["markdown_path"],
            html_path=paths["html_path"],
            pdf_path=paths["pdf_path"],
            created_at=to_iso(utcnow()),
            stats=stats,
        )
        self.repository.save_report(record)
        return ReportBundle(document=document, record=record, paths=paths)

    # ----------------------------------------------------------------- rendering
    def _title(self, date_label: str) -> str:
        if self.kind == "weekly":
            return f"Weekly Intelligence Assessment — {date_label}"
        return f"Daily Intelligence Brief — {date_label}"

    def _render(
        self,
        *,
        title: str,
        date_label: str,
        since: str,
        until: str,
        articles: list[Article],
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
        stats: dict[str, Any],
    ) -> str:
        lines: list[str] = [f"# {title}", ""]
        lines.append(
            f"**Reporting period:** {since[:16].replace('T', ' ')} → "
            f"{until[:16].replace('T', ' ')} UTC  "
        )
        lines.append(f"**Generated:** {to_iso(utcnow())[:19].replace('T', ' ')} UTC  ")
        lines.append(
            "**Evidence base:** "
            f"{len(articles)} collected item(s) from {stats['sources']} source(s); "
            f"{len(events)} clustered development(s)."
        )
        lines.append("")
        if not articles:
            lines.extend(
                [
                    "> **Insufficient information.** No public material was collected in the "
                    "reporting window. Sections below state this explicitly rather than "
                    "inventing developments. Run the collection pipeline or widen the window.",
                    "",
                ]
            )

        lines.extend(self._executive_summary(articles, events, analyses))
        lines.extend(self._key_developments(events, analyses))
        lines.extend(
            self._assessment(
                "Political Assessment",
                events,
                analyses,
                {"political_development", "political_economy", "international_relations"},
            )
        )
        lines.extend(
            self._assessment(
                "Economic Assessment",
                events,
                analyses,
                {"economic", "political_economy", "trade_supply_chain", "energy_security"},
            )
        )
        lines.extend(
            self._assessment(
                "Security Assessment",
                events,
                analyses,
                {"defence_security", "cybersecurity", "conflict_instability"},
            )
        )
        lines.extend(
            self._assessment(
                "Geopolitical Developments",
                events,
                analyses,
                {"geopolitics", "international_relations"},
            )
        )
        lines.extend(self._academic_section(articles))
        lines.extend(self._regional_section(events))
        lines.extend(self._trend_section())
        lines.extend(self._risk_indicators(events, analyses))
        lines.extend(self._implications_section(events, analyses))
        lines.extend(self._outlook(events, analyses))
        lines.extend(self._alternative_scenarios(events, analyses))
        lines.extend(self._information_gaps(events, analyses))
        lines.extend(self._sources_section(articles))
        lines.extend(
            [
                "---",
                "",
                "**Methodology note.** This report is assembled from actually collected public "
                "sources. Deterministic sections summarise metadata; AI-generated judgments are "
                "labelled and may be absent when inference is unavailable. Confidence describes "
                "the strength of the reporting base, not the truth of the claims.",
                "",
                format_stats_table(stats),
                "",
            ]
        )
        return "\n".join(lines)

    # ------------------------------------------------------------------ sections
    def _executive_summary(
        self,
        articles: list[Article],
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 1. Executive Summary", ""]
        if not articles:
            lines.extend(["No collected information in the reporting period.", ""])
            return lines
        topic_counts: dict[str, int] = {}
        for article in articles:
            for topic in article.topics[:1] or ["unclassified"]:
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
        top_topics = sorted(topic_counts.items(), key=lambda item: -item[1])[:4]
        lines.append(
            f"The platform collected **{len(articles)} items** from "
            f"**{len({a.source_id for a in articles})} sources** and grouped them into "
            f"**{len(events)} developments**."
        )
        if top_topics:
            lines.append(
                "Leading themes: "
                + ", ".join(f"{self.catalog.label(topic)} ({count})" for topic, count in top_topics)
                + "."
            )
        if events:
            lines.append("")
            lines.append("**Highest-ranked developments:**")
            for event in events[:5]:
                lines.append(
                    f"- {event.title} "
                    f"({event.confidence} confidence, {event.article_count} item(s))"
                )
        ai_summaries = sum(
            1
            for key, analysis in analyses.items()
            if key[1] == "event_brief" and analysis.status == "processed"
        )
        lines.append("")
        if ai_summaries:
            lines.append(
                f"AI-generated event summaries are available for {ai_summaries} development(s); "
                "they are reproduced in section 2 with their confidence labels."
            )
        else:
            lines.append(
                "No AI event summaries were available for this period. The report therefore "
                "relies on deterministic metadata summaries and clearly labelled rule-based "
                "assessments; no summary text was fabricated."
            )
        lines.append("")
        return lines

    def _key_developments(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 2. Key Intelligence Developments", ""]
        if not events:
            lines.extend(
                [
                    "No development met the clustering threshold in this period. This is a "
                    "statement about the evidence base, not a judgment that nothing happened.",
                    "",
                ]
            )
            return lines
        for index, event in enumerate(events[:MAX_DETAILED_EVENTS], start=1):
            lines.extend(self._event_block(index, event, analyses))
        if len(events) > MAX_DETAILED_EVENTS:
            lines.append(
                f"_{len(events) - MAX_DETAILED_EVENTS} further development(s) are available in "
                "the event analysis dashboard._"
            )
            lines.append("")
        return lines

    def _event_block(
        self,
        index: int,
        event: EventRecord,
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        brief = analyses.get((event.id, "event_brief"))
        implications = analyses.get((event.id, "implications"))
        confidence = analyses.get((event.id, "confidence"))
        articles = self.repository.event_articles(event.id)
        confidence_payload = confidence.payload if confidence else {}
        lines = [
            f"### 2.{index} {event.title}",
            "",
            f"**Category:** {self.catalog.label(event.category)} | "
            f"**Country/region:** {event.country or 'unclear'} / {event.region or 'unclear'} | "
            f"**Confidence:** {event.confidence}",
            "",
            f"**First seen:** {event.first_seen[:16].replace('T', ' ')} | "
            f"**Last seen:** {event.last_seen[:16].replace('T', ' ')} | "
            f"**Supporting items:** {event.article_count} from "
            f"{len({a.source_id for a in articles})} source(s)",
            "",
        ]
        if brief and brief.status == "processed" and brief.payload.get("summary"):
            payload = brief.payload
            lines.append(label_block("Summary", str(payload.get("summary", ""))))
            lines.append("")
            lines.append(
                "_AI-generated analysis validated against a structured schema; "
                "local models can still err, so verify claims against the linked "
                "sources. Source text was treated as untrusted data._"
            )
        else:
            lines.append(
                label_block(
                    "Summary",
                    event.summary or "No summary text is available; see the linked sources.",
                )
            )
            lines.append("")
            lines.append(
                "_Deterministic event summary assembled from collected metadata; "
                "no AI brief was produced for this development._"
            )
        lines.append("")

        # Structured intelligence block, only from validated AI output.
        summary_payload = brief.payload if brief else {}
        structured = {
            "WHAT HAPPENED": summary_payload.get("what_happened"),
            "WHO IS INVOLVED": summary_payload.get("who_is_involved"),
            "WHERE": summary_payload.get("where"),
            "WHEN": summary_payload.get("when"),
            "WHY IT MATTERS": summary_payload.get("why_it_matters"),
            "WHAT HAS CHANGED": summary_payload.get("what_changed"),
        }
        if any(structured.values()):
            for label, value in structured.items():
                if value:
                    lines.append(label_block(label, str(value)))
            lines.append("")

        if implications and implications.payload:
            payload = implications.payload
            lines.append(
                label_block(
                    "POTENTIAL IMPLICATIONS", "; ".join(map(str, payload.get("implications", [])))
                )
            )
            if payload.get("watch_items"):
                lines.append(
                    label_block("WHAT TO MONITOR NEXT", "; ".join(map(str, payload["watch_items"])))
                )
            lines.append("")
            lines.append(
                f"_Implication method: {implications.model or 'rule-based'} / "
                f"{implications.status}._"
            )
            lines.append("")

        # Distinguish evidence classes.
        if summary_payload.get("verified_facts"):
            lines.append("**Verified facts (as reported):**")
            lines.append(bullet_list([str(x) for x in summary_payload["verified_facts"]]))
        if summary_payload.get("reported_claims"):
            lines.append("")
            lines.append("**Reported claims (not independently verified):**")
            lines.append(bullet_list([str(x) for x in summary_payload["reported_claims"]]))
        if summary_payload.get("analytical_judgments"):
            lines.append("")
            lines.append("**Analytical judgments:**")
            lines.append(bullet_list([str(x) for x in summary_payload["analytical_judgments"]]))
        if summary_payload.get("alternative_explanations"):
            lines.append("")
            lines.append("**Alternative explanations:**")
            lines.append(bullet_list([str(x) for x in summary_payload["alternative_explanations"]]))
        gaps = list(map(str, summary_payload.get("information_gaps", [])))
        gaps.extend(map(str, confidence_payload.get("information_gaps", [])))
        if gaps:
            lines.append("")
            lines.append("**Information gaps:**")
            lines.append(bullet_list(sorted(set(gaps))))
        if lines and lines[-1] != "":
            lines.append("")

        if articles:
            lines.append("**Sources:**")
            lines.extend(
                source_link(article.title, article.url, article.source_name, article.published_at)
                for article in articles[:8]
            )
            lines.append("")
        return lines

    def _assessment(
        self,
        title: str,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
        topics: set[str],
    ) -> list[str]:
        selected = [event for event in events if event.category in topics]
        lines = [f"## {title}", ""]
        if not selected:
            lines.extend(
                [
                    "No collected development in this period was classified into "
                    "this assessment area.",
                    "",
                ]
            )
            return lines
        lines.append(
            f"{len(selected)} development(s) were classified in this area. "
            "The summary below is deterministic and does not replace source reading."
        )
        lines.append("")
        for event in selected[:5]:
            confidence = analyses.get((event.id, "confidence"))
            score = confidence.payload.get("score") if confidence else None
            suffix = f" — reporting confidence {event.confidence}"
            if score is not None:
                suffix += f" ({score:.2f})"
            lines.append(f"- **{event.title}**{suffix}")
            if event.summary:
                lines.append(f"  {event.summary[:280]}")
        lines.append("")
        return lines

    def _academic_section(self, articles: list[Article]) -> list[str]:
        academic = [article for article in articles if article.category == "academic"]
        lines = ["## 7. Academic and Strategic Research", ""]
        if not academic:
            lines.extend(["No academic publications were collected in this period.", ""])
            return lines
        lines.append(f"{len(academic)} recent publication(s) matched the configured topics.")
        lines.append("")
        for article in academic[:12]:
            detail = []
            if article.journal:
                detail.append(f"*{article.journal}*")
            if article.doi:
                detail.append(f"DOI: {article.doi}")
            if article.open_access:
                detail.append("open access")
            suffix = f" — {'; '.join(detail)}" if detail else ""
            lines.append(f"- [{article.title}]({article.url}){suffix}")
            if article.summary:
                lines.append(f"  {article.summary[:240]}")
        lines.append("")
        return lines

    def _regional_section(self, events: list[EventRecord]) -> list[str]:
        lines = ["## 8. Regional Assessments", ""]
        regions: dict[str, list[EventRecord]] = {}
        for event in events:
            regions.setdefault(event.region or "Unspecified", []).append(event)
        if not regions:
            lines.extend(["No regional developments were identified.", ""])
            return lines
        for region in sorted(regions):
            lines.append(f"### {region}")
            lines.append("")
            for event in regions[region][:4]:
                lines.append(
                    f"- {event.title} ({event.country or 'unclear'}, {event.confidence} confidence)"
                )
            lines.append("")
        return lines

    def _trend_section(self) -> list[str]:
        from osint_monitor.intelligence.trend_analysis import TrendAnalyzer

        report = TrendAnalyzer(self.repository, self.catalog).analyze(days=7, baseline_days=7)
        lines = ["## 9. Emerging Trends", ""]
        lines.append(
            f"Deterministic analysis of the last 7 days ({report.total_articles} item(s)); "
            "growth compares with the preceding 7 days."
        )
        lines.append("")
        if report.signals:
            lines.extend(bullet_list(report.signals))
        else:
            lines.append("- No trend signal exceeded the reporting threshold.")
        lines.append("")
        if report.topic_growth:
            lines.append("| Topic | Recent | Change vs baseline |")
            lines.append("|---|---:|---:|")
            for topic, rate in list(report.topic_growth.items())[:8]:
                lines.append(
                    f"| {self.catalog.label(topic)} | {report.topic_counts.get(topic, 0)} | "
                    f"{rate:+.0%} |"
                )
            lines.append("")
        return lines

    def _risk_indicators(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 10. Risk Indicators", ""]
        lines.append(
            "These are observable reporting indicators, not a quantified risk score. "
            "They show where collection volume, source diversity and topic concentration coincide."
        )
        lines.append("")
        risky = [
            event
            for event in events
            if event.category
            in {"defence_security", "conflict_instability", "cybersecurity", "energy_security"}
            or event.significance >= 0.6
        ]
        if not risky:
            lines.extend(["No elevated indicators were identified from collected metadata.", ""])
            return lines
        for event in risky[:10]:
            confidence = analyses.get((event.id, "confidence"))
            score = confidence.payload.get("score") if confidence else None
            lines.append(
                f"- **{self.catalog.label(event.category)}** — {event.title} "
                f"(significance {event.significance:.2f}"
                + (f", confidence {score:.2f}" if isinstance(score, (int, float)) else "")
                + ")"
            )
        lines.append("")
        return lines

    def _implications_section(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 11. Potential Implications", ""]
        found = False
        for event in events[:MAX_DETAILED_EVENTS]:
            analysis = analyses.get((event.id, "implications"))
            if not analysis or not analysis.payload:
                continue
            payload = analysis.payload
            items = [str(item) for item in payload.get("implications", [])]
            if not items and not payload.get("risks"):
                continue
            found = True
            lines.append(f"### {event.title}")
            lines.append("")
            if items:
                lines.extend(f"- [Analytical judgment] {item}" for item in items)
            for risk in payload.get("risks", []):
                lines.append(f"- [Risk] {risk}")
            for opportunity in payload.get("opportunities", []):
                lines.append(f"- [Opportunity] {opportunity}")
            lines.append("")
        if not found:
            lines.extend(
                [
                    "No validated implication assessment was produced. The platform does not "
                    "invent implications when the evidence or model output is unavailable.",
                    "",
                ]
            )
        return lines

    def _outlook(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 12. Outlook", ""]
        if not events:
            lines.extend(["No forward assessment can be made without collected developments.", ""])
            return lines
        lines.append(
            "The following monitoring priorities follow from the collected developments. "
            "They are rule-based unless an AI assessment is explicitly cited."
        )
        lines.append("")
        watch: list[str] = []
        for event in events[:6]:
            analysis = analyses.get((event.id, "implications"))
            if analysis and analysis.payload.get("watch_items"):
                watch.extend(str(item) for item in analysis.payload["watch_items"])
            else:
                watch.append(f"Follow-up reporting on: {event.title}")
        lines.extend(bullet_list(list(dict.fromkeys(watch))[:10]))
        lines.append("")
        return lines

    def _alternative_scenarios(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 13. Alternative Scenarios", ""]
        alternatives: list[str] = []
        for event in events[:MAX_DETAILED_EVENTS]:
            analysis = analyses.get((event.id, "event_brief"))
            if analysis and analysis.payload.get("alternative_explanations"):
                alternatives.extend(
                    f"{event.title}: {item}"
                    for item in analysis.payload["alternative_explanations"]
                )
        if alternatives:
            lines.extend(bullet_list(alternatives))
        else:
            lines.append(
                "No validated alternative-scenario output is available for this period. "
                "The platform does not generate speculative scenarios without model support."
            )
        lines.append("")
        return lines

    def _information_gaps(
        self,
        events: list[EventRecord],
        analyses: dict[tuple[str | None, str], Any],
    ) -> list[str]:
        lines = ["## 14. Information Gaps", ""]
        gaps: list[str] = []
        for event in events:
            confidence = analyses.get((event.id, "confidence"))
            if confidence and confidence.payload.get("information_gaps"):
                gaps.extend(str(item) for item in confidence.payload["information_gaps"])
            brief = analyses.get((event.id, "event_brief"))
            if brief and brief.payload.get("information_gaps"):
                gaps.extend(str(item) for item in brief.payload["information_gaps"])
        if gaps:
            lines.extend(bullet_list(sorted(set(gaps))[:20]))
        else:
            lines.append("- No explicit information-gap assessment was produced for this period.")
        lines.append("")
        return lines

    def _sources_section(self, articles: list[Article]) -> list[str]:
        lines = ["## 15. Sources and References", ""]
        if not articles:
            lines.extend(["No sources were collected in the reporting window.", ""])
            return lines
        ordered = sorted(
            articles,
            key=lambda article: (article.source_name, article.published_at or ""),
        )
        for index, article in enumerate(ordered[:80], start=1):
            lines.append(
                f"{index}. [{article.title}]({article.url}) — *{article.source_name}*"
                + (f", {article.published_at[:10]}" if article.published_at else "")
                + (f", DOI {article.doi}" if article.doi else "")
            )
        if len(ordered) > 80:
            lines.append(
                f"\n_{len(ordered) - 80} additional item(s) are archived in the database._"
            )
        lines.append("")
        return lines


class DailyReportGenerator(ReportGenerator):
    """Generate the previous-24-hours intelligence brief."""

    kind = "daily"
    hours = 24


def generate_daily_report(
    settings: Settings, repository: Repository, catalog: TopicCatalog
) -> ReportBundle:
    return DailyReportGenerator(settings, repository, catalog).generate()
