"""Dashboard visual theme and shared UI helpers."""

from __future__ import annotations

import html
from typing import Any

import plotly.graph_objects as go
import streamlit as st

CSS = """
<style>
:root {
  --bg: #0b1220;
  --panel: #111a2b;
  --panel-2: #16213a;
  --border: #24344f;
  --text: #dbe4f0;
  --muted: #8fa3bd;
  --accent: #4da3ff;
  --amber: #f0b429;
  --green: #3ddc97;
  --red: #ff6b6b;
}
.stApp { background: radial-gradient(1200px 600px at 20% -10%, #14233d 0%, #0b1220 55%); }
h1, h2, h3 { color: #f2f7ff !important; letter-spacing: -0.01em; }
h2 { border-left: 3px solid var(--accent); padding-left: 10px; }
p, li, label, span { color: var(--text); }
[data-testid="stSidebar"] { background: #0d1626; border-right: 1px solid var(--border); }
[data-testid="stMetric"] {
  background: linear-gradient(160deg, var(--panel-2), var(--panel));
  border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px;
}
[data-testid="stMetricLabel"] { color: var(--muted) !important; }
[data-testid="stMetricValue"] { color: #f2f7ff !important; }
.osint-metric {
  background: linear-gradient(160deg, var(--panel-2), var(--panel));
  border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px;
  min-height: 86px;
}
.osint-metric-label {
  color: var(--muted); font-size: 14px; line-height: 1.25; margin-bottom: 4px;
  overflow-wrap: anywhere;
}
.osint-metric-value {
  color: #f2f7ff; font-size: 28px; font-weight: 650; line-height: 1.15;
  overflow-wrap: anywhere;
}
.osint-metric-value.osint-metric-small { font-size: 20px; }
.osint-metric-value.osint-metric-tiny { font-size: 15px; }
.osint-brand {
  font-size: 11px; letter-spacing: .22em; text-transform: uppercase;
  color: var(--accent); font-weight: 700; margin-bottom: 2px;
}
.osint-title { font-size: 30px; font-weight: 750; color: #f2f7ff; margin: 0 0 4px; }
.osint-sub { color: var(--muted); font-size: 14px; margin-bottom: 18px; }
.osint-card {
  background: linear-gradient(160deg, var(--panel-2), var(--panel));
  border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px; margin-bottom: 12px;
}
.osint-tag {
  display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: 11px;
  border: 1px solid var(--border); color: #9ecbff; margin-right: 6px; background: #101c30;
}
.osint-warn {
  border: 1px solid #6b4d12; background: #2a2110; color: #ffd479;
  padding: 10px 14px; border-radius: 10px; margin-bottom: 14px; font-size: 13px;
}
.osint-ok {
  border: 1px solid #14563f; background: #0e2a21; color: #7ff0bd;
  padding: 10px 14px; border-radius: 10px; margin-bottom: 14px; font-size: 13px;
}
div[data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 10px; }
.stLinkButton a, .stDownloadButton button {
  border-radius: 8px !important; border: 1px solid var(--border) !important;
}
hr { border-color: var(--border); }
</style>
"""

PLOTLY_TEMPLATE = "plotly_dark"


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(
        '<div class="osint-brand">OSINT Intelligence Platform</div>', unsafe_allow_html=True
    )
    st.markdown(f'<div class="osint-title">{title}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<div class="osint-sub">{subtitle}</div>', unsafe_allow_html=True)


def metric_row(metrics: list[tuple[str, Any, str | None]]) -> None:
    """Render compact metric cards that keep long labels and values readable."""
    columns = st.columns(len(metrics))
    for column, (label, value, help_text) in zip(columns, metrics, strict=False):
        title = f' title="{html.escape(help_text)}"' if help_text else ""
        text = str(value)
        if len(text) > 12:
            value_class = "osint-metric-value osint-metric-tiny"
        elif len(text) > 7:
            value_class = "osint-metric-value osint-metric-small"
        else:
            value_class = "osint-metric-value"
        column.markdown(
            f'<div class="osint-metric"{title}>'
            f'<div class="osint-metric-label">{html.escape(str(label))}</div>'
            f'<div class="{value_class}">{html.escape(text)}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )


def demo_banner(has_demo: bool) -> None:
    if has_demo:
        st.markdown(
            '<div class="osint-warn"><strong>Demonstration data present.</strong> '
            "Rows marked with source <code>demo</code> are synthetic and are shown only to "
            "exercise the interface. They are excluded from generated reports.</div>",
            unsafe_allow_html=True,
        )


def info_banner(text: str, *, ok: bool = False) -> None:
    css = "osint-ok" if ok else "osint-warn"
    st.markdown(f'<div class="{css}">{text}</div>', unsafe_allow_html=True)


def style_figure(figure: go.Figure, *, height: int = 340) -> go.Figure:
    figure.update_layout(
        template=PLOTLY_TEMPLATE,
        height=height,
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#dbe4f0", "size": 12},
        legend={"bgcolor": "rgba(0,0,0,0)"},
        colorway=["#4da3ff", "#3ddc97", "#f0b429", "#ff6b6b", "#a78bfa", "#22d3ee"],
    )
    figure.update_xaxes(gridcolor="#1c2a42", zerolinecolor="#24344f")
    figure.update_yaxes(gridcolor="#1c2a42", zerolinecolor="#24344f")
    return figure


def confidence_badge(level: str) -> str:
    colours = {"high": "#3ddc97", "medium": "#f0b429", "low": "#ff6b6b"}
    colour = colours.get(level, "#8fa3bd")
    return (
        f'<span class="osint-tag" style="border-color:{colour};color:{colour}">'
        f"{level.upper()} confidence</span>"
    )


def article_table(frame: Any, *, height: int = 520) -> Any:
    return st.dataframe(
        frame,
        width="stretch",
        height=height,
        hide_index=True,
        column_config={
            "url": st.column_config.LinkColumn("Source", display_text="open"),
            "relevance": st.column_config.ProgressColumn(
                "Relevance", min_value=0.0, max_value=1.0, format="%.2f"
            ),
        },
    )
