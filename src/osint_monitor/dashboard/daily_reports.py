"""Daily and weekly report dashboard page."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from osint_monitor.dashboard.components import get_data
from osint_monitor.dashboard.theme import demo_banner, info_banner, metric_row, page_header
from osint_monitor.reporting.daily_report import DailyReportGenerator
from osint_monitor.reporting.weekly_report import WeeklyReportGenerator


def _read(path: str | None, *, binary: bool = False) -> bytes | str | None:
    if not path:
        return None
    file_path = Path(path)
    if not file_path.is_file():
        return None
    return file_path.read_bytes() if binary else file_path.read_text(encoding="utf-8")


def render() -> None:
    data = get_data()
    page_header(
        "Daily Reports",
        "Archived intelligence briefs with Markdown, HTML and PDF exports.",
    )
    demo_banner(data.has_demo_data())

    reports = data.reports(limit=100)
    metric_row(
        [
            ("Archived reports", len(reports), None),
            ("Daily", sum(1 for report in reports if report.kind == "daily"), None),
            ("Weekly", sum(1 for report in reports if report.kind == "weekly"), None),
            (
                "Latest",
                reports[0].report_date if reports else "—",
                None,
            ),
        ]
    )

    st.markdown("## Generate a report")
    st.caption(
        "The daily brief covers the previous 24 hours by default. Reports only include "
        "actually collected information; sections state explicitly when evidence is absent."
    )
    left, right = st.columns(2)
    with left:
        if st.button("Generate daily report (last 24 hours)", type="primary"):
            with st.spinner("Collecting stored evidence and rendering exports…"):
                bundle = DailyReportGenerator(
                    data.settings, data.repository, data.catalog
                ).generate()
            info_banner(
                f"Generated {bundle.record.id} with "
                f"{bundle.document.stats.get('articles', 0)} item(s) and "
                f"{bundle.document.stats.get('events', 0)} development(s).",
                ok=True,
            )
            st.rerun()
    with right:
        if st.button("Generate weekly report (last 7 days)"):
            with st.spinner("Rendering weekly assessment…"):
                bundle = WeeklyReportGenerator(
                    data.settings, data.repository, data.catalog
                ).generate()
            info_banner(f"Generated {bundle.record.id}.", ok=True)
            st.rerun()

    st.markdown("## Report archive")
    if not reports:
        st.info(
            "No reports have been generated yet. Run the pipeline first "
            "(`python -m osint_monitor.scheduler.daily_scheduler --run-now`) or use the "
            "buttons above."
        )
        return

    frame = data.report_frame()
    st.dataframe(frame, width="stretch", hide_index=True, height=260)

    options = {f"{report.report_date} — {report.title}": report for report in reports}
    selected = st.selectbox("Open a report", options=list(options), key="report_selected")
    if not selected:
        return
    report = options[selected]
    st.markdown(f"### {report.title}")
    st.caption(f"Report id `{report.id}` · created {report.created_at[:19].replace('T', ' ')} UTC")

    columns = st.columns(3)
    markdown_text = _read(report.markdown_path)
    html_bytes = _read(report.html_path, binary=True)
    pdf_bytes = _read(report.pdf_path, binary=True)
    if isinstance(markdown_text, str):
        columns[0].download_button(
            "Download Markdown",
            data=markdown_text,
            file_name=f"{report.id}.md",
            mime="text/markdown",
        )
    if isinstance(html_bytes, bytes):
        columns[1].download_button(
            "Download HTML",
            data=html_bytes,
            file_name=f"{report.id}.html",
            mime="text/html",
        )
    if isinstance(pdf_bytes, bytes):
        columns[2].download_button(
            "Download PDF",
            data=pdf_bytes,
            file_name=f"{report.id}.pdf",
            mime="application/pdf",
        )
    if isinstance(markdown_text, str):
        with st.expander("Preview report", expanded=True):
            st.markdown(markdown_text)
    else:
        st.warning("The archived Markdown file is missing from disk.")
