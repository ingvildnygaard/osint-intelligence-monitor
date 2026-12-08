"""Report export to Markdown, HTML and PDF with date-based archiving."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from osint_monitor.config import Settings
from osint_monitor.reporting.report_templates import ReportDocument, markdown_to_html

_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


class ReportExporter:
    """Write a report to disk in all supported formats."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def export(self, document: ReportDocument, *, kind: str = "daily") -> dict[str, str]:
        directory = self.settings.reports_dir / kind / document.report_date
        directory.mkdir(parents=True, exist_ok=True)
        base = directory / document.report_id

        markdown_path = base.with_suffix(".md")
        html_path = base.with_suffix(".html")
        pdf_path = base.with_suffix(".pdf")

        markdown_path.write_text(document.markdown, encoding="utf-8")
        html_text = markdown_to_html(
            document.markdown,
            title=document.title,
            subtitle=f"Report date: {document.report_date}",
        )
        html_path.write_text(html_text, encoding="utf-8")
        markdown_to_pdf(document.markdown, pdf_path, title=document.title)

        return {
            "markdown_path": str(markdown_path),
            "html_path": str(html_path),
            "pdf_path": str(pdf_path),
        }


def markdown_to_pdf(markdown_text: str, path: Path, *, title: str) -> None:
    """Render Markdown to a simple, readable PDF using reportlab."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font_name = "Helvetica"
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                pdfmetrics.registerFont(TTFont("OSINTUnicode", candidate))
                font_name = "OSINTUnicode"
                break
            except Exception:
                continue

    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "OSINTBody", parent=styles["BodyText"], fontName=font_name, fontSize=9.5, leading=13
    )
    h1 = ParagraphStyle(
        "OSINTH1",
        parent=body,
        fontSize=17,
        leading=21,
        textColor=HexColor("#1a3a63"),
        spaceAfter=10,
    )
    h2 = ParagraphStyle(
        "OSINTH2",
        parent=body,
        fontSize=13,
        leading=16,
        textColor=HexColor("#1a3a63"),
        spaceBefore=12,
    )
    h3 = ParagraphStyle(
        "OSINTH3",
        parent=body,
        fontSize=11,
        leading=14,
        textColor=HexColor("#24344f"),
        spaceBefore=8,
    )
    bullet = ParagraphStyle("OSINTBullet", parent=body, leftIndent=12, bulletIndent=2)

    story: list[Any] = [Paragraph(html.escape(title), h1)]
    for raw_line in markdown_text.splitlines():
        line = raw_line.rstrip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        if line.startswith("# "):
            continue  # document title is rendered above
        if line.startswith("## "):
            story.append(Paragraph(html.escape(line[3:]), h2))
        elif line.startswith("### "):
            story.append(Paragraph(html.escape(line[4:]), h3))
        elif line.startswith("- "):
            story.append(Paragraph(html.escape(line[2:]), bullet, bulletText="•"))
        elif line.startswith("|"):
            story.append(
                Paragraph(
                    html.escape(line),
                    ParagraphStyle(
                        "OSINTTable", parent=body, fontName="Courier", fontSize=7.5, leading=9.5
                    ),
                )
            )
        else:
            text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", line)
            text = re.sub(r"[*_`]{1,3}", "", text)
            story.append(Paragraph(html.escape(text), body))

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=title,
    )
    doc.build(story)
