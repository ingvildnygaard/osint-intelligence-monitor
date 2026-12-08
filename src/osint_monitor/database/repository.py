"""SQLite repository: all persistence and query operations for the platform."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from osint_monitor.database.migrations import migrate
from osint_monitor.database.models import (
    AnalysisRecord,
    Article,
    EventRecord,
    PipelineRun,
    ReportRecord,
    SourceHealth,
    SourceRecord,
)
from osint_monitor.utils import canonical_url, to_iso, utcnow


def _json_list(values: list[str]) -> str:
    return json.dumps(sorted({value for value in values if value}))


def _load_list(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return []
    return [str(item) for item in data] if isinstance(data, list) else []


def _load_dict(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return cast(dict[str, Any], data) if isinstance(data, dict) else {}


class Repository:
    """Data access layer over SQLite.

    Each operation uses its own connection, which keeps the repository safe to
    share between Streamlit threads and background collectors.
    """

    def __init__(self, database_path: Path | str) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> int:
        with self._connect() as connection:
            return migrate(connection)

    # ------------------------------------------------------------------ sources
    def upsert_source(self, source: SourceRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sources (
                    id, name, category, type, url, country, topics, reliability,
                    status, enabled, last_checked, last_success,
                    consecutive_failures, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    category = excluded.category,
                    type = excluded.type,
                    url = excluded.url,
                    country = excluded.country,
                    topics = excluded.topics,
                    reliability = excluded.reliability,
                    enabled = excluded.enabled,
                    notes = excluded.notes
                """,
                (
                    source.id,
                    source.name,
                    source.category,
                    source.type,
                    source.url,
                    source.country,
                    _json_list(source.topics),
                    source.reliability,
                    source.status,
                    int(source.enabled),
                    source.last_checked,
                    source.last_success,
                    source.consecutive_failures,
                    source.notes,
                ),
            )

    def sync_sources(self, sources: list[SourceRecord]) -> int:
        for source in sources:
            self.upsert_source(source)
        return len(sources)

    def list_sources(self, *, enabled_only: bool = False) -> list[SourceRecord]:
        query = "SELECT * FROM sources"
        params: tuple[Any, ...] = ()
        if enabled_only:
            query += " WHERE enabled = 1"
        query += " ORDER BY category, name"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._row_to_source(row) for row in rows]

    def get_source(self, source_id: str) -> SourceRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return self._row_to_source(row) if row else None

    def record_health(self, health: SourceHealth) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO source_health (
                    source_id, checked_at, status, http_status, latency_ms, items, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    health.source_id,
                    health.checked_at,
                    health.status,
                    health.http_status,
                    health.latency_ms,
                    health.items,
                    health.error,
                ),
            )
            current = connection.execute(
                "SELECT consecutive_failures FROM sources WHERE id = ?", (health.source_id,)
            ).fetchone()
            failures = int(current["consecutive_failures"]) if current else 0
            healthy = health.status == "ok"
            failures = 0 if healthy else failures + 1
            connection.execute(
                """
                UPDATE sources SET
                    status = ?,
                    last_checked = ?,
                    last_success = CASE WHEN ? THEN ? ELSE last_success END,
                    consecutive_failures = ?
                WHERE id = ?
                """,
                (
                    "active" if healthy else ("degraded" if failures < 3 else "disabled"),
                    health.checked_at,
                    int(healthy),
                    health.checked_at,
                    failures,
                    health.source_id,
                ),
            )

    def recent_health(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM source_health ORDER BY checked_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    # ----------------------------------------------------------------- articles
    def insert_article(self, article: Article) -> bool:
        payload = article.model_dump()
        canonical = payload.get("canonical_url") or canonical_url(article.url)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO articles (
                    id, source_id, source_name, category, title, url, canonical_url,
                    author, published_at, fetched_at, summary, content, language,
                    country, region, doi, journal, open_access, full_text_url,
                    topics, relevance_score, ai_status, content_hash, is_demo,
                    raw_metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    article.id,
                    article.source_id,
                    article.source_name,
                    article.category,
                    article.title,
                    article.url,
                    canonical,
                    article.author,
                    article.published_at,
                    article.fetched_at,
                    article.summary,
                    article.content,
                    article.language,
                    article.country,
                    article.region,
                    article.doi,
                    article.journal,
                    int(article.open_access),
                    article.full_text_url,
                    _json_list(article.topics),
                    article.relevance_score,
                    article.ai_status,
                    article.content_hash,
                    int(article.is_demo),
                    json.dumps(payload.get("raw_metadata") or {}, default=str),
                ),
            )
            return cursor.rowcount > 0

    def insert_articles(self, articles: list[Article]) -> tuple[int, int]:
        inserted = 0
        for article in articles:
            if self.insert_article(article):
                inserted += 1
        return inserted, len(articles) - inserted

    def article_exists(self, url: str) -> bool:
        canonical = canonical_url(url)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM articles WHERE canonical_url = ? LIMIT 1", (canonical,)
            ).fetchone()
        return row is not None

    def get_article(self, article_id: str) -> Article | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM articles WHERE id = ?", (article_id,)
            ).fetchone()
        return self._row_to_article(row) if row else None

    def list_articles(
        self,
        *,
        category: str | None = None,
        topic: str | None = None,
        country: str | None = None,
        source_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        search: str | None = None,
        ai_status: str | None = None,
        include_demo: bool = True,
        limit: int = 200,
        offset: int = 0,
    ) -> list[Article]:
        where, params = self._article_filters(
            category=category,
            topic=topic,
            country=country,
            source_id=source_id,
            since=since,
            until=until,
            search=search,
            ai_status=ai_status,
            include_demo=include_demo,
        )
        query = (
            f"SELECT * FROM articles {where} "
            "ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ? OFFSET ?"
        )
        with self._connect() as connection:
            rows = connection.execute(query, (*params, limit, offset)).fetchall()
        return [self._row_to_article(row) for row in rows]

    def count_articles(
        self,
        *,
        category: str | None = None,
        topic: str | None = None,
        country: str | None = None,
        source_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        search: str | None = None,
        ai_status: str | None = None,
        include_demo: bool = True,
    ) -> int:
        where, params = self._article_filters(
            category=category,
            topic=topic,
            country=country,
            source_id=source_id,
            since=since,
            until=until,
            search=search,
            ai_status=ai_status,
            include_demo=include_demo,
        )
        with self._connect() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS n FROM articles {where}", params
            ).fetchone()
        return int(row["n"]) if row else 0

    def _article_filters(
        self,
        *,
        category: str | None,
        topic: str | None,
        country: str | None,
        source_id: str | None,
        since: str | None,
        until: str | None,
        search: str | None,
        ai_status: str | None,
        include_demo: bool,
    ) -> tuple[str, tuple[Any, ...]]:
        clauses: list[str] = []
        params: list[Any] = []
        if category:
            clauses.append("category = ?")
            params.append(category)
        if topic:
            clauses.append("topics LIKE ?")
            params.append(f'%"{topic}"%')
        if country:
            clauses.append("country = ?")
            params.append(country)
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id)
        if since:
            clauses.append("COALESCE(published_at, fetched_at) >= ?")
            params.append(since)
        if until:
            clauses.append("COALESCE(published_at, fetched_at) <= ?")
            params.append(until)
        if ai_status:
            clauses.append("ai_status = ?")
            params.append(ai_status)
        if not include_demo:
            clauses.append("is_demo = 0")
        if search:
            clauses.append("(title LIKE ? OR summary LIKE ? OR content LIKE ?)")
            needle = f"%{search}%"
            params.extend([needle, needle, needle])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return where, tuple(params)

    def pending_articles(self, limit: int = 20) -> list[Article]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM articles
                WHERE ai_status = 'pending' AND is_demo = 0
                ORDER BY COALESCE(published_at, fetched_at) DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_article(row) for row in rows]

    def set_ai_status(self, article_id: str, status: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE articles SET ai_status = ? WHERE id = ?", (status, article_id)
            )

    def update_article_enrichment(
        self,
        article_id: str,
        *,
        topics: list[str] | None = None,
        relevance_score: float | None = None,
        country: str | None = None,
        region: str | None = None,
    ) -> None:
        sets: list[str] = []
        params: list[Any] = []
        if topics is not None:
            sets.append("topics = ?")
            params.append(_json_list(topics))
        if relevance_score is not None:
            sets.append("relevance_score = ?")
            params.append(relevance_score)
        if country is not None:
            sets.append("country = ?")
            params.append(country)
        if region is not None:
            sets.append("region = ?")
            params.append(region)
        if not sets:
            return
        params.append(article_id)
        # ``sets`` contains only fixed column fragments defined above; all
        # user-supplied values remain bound parameters.
        with self._connect() as connection:
            connection.execute(f"UPDATE articles SET {', '.join(sets)} WHERE id = ?", params)

    def search_local(self, query: str, *, limit: int = 50) -> list[Article]:
        needle = f"%{query}%"
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM articles
                WHERE title LIKE ? OR summary LIKE ? OR content LIKE ?
                ORDER BY COALESCE(published_at, fetched_at) DESC
                LIMIT ?
                """,
                (needle, needle, needle, limit),
            ).fetchall()
        return [self._row_to_article(row) for row in rows]

    def add_entities(self, article_id: str, entities: list[tuple[str, str]]) -> None:
        with self._connect() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO article_entities (article_id, name, type) VALUES (?, ?, ?)",
                [(article_id, name, kind) for name, kind in entities],
            )

    def article_entities(self, article_id: str) -> list[tuple[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT name, type FROM article_entities WHERE article_id = ? ORDER BY name",
                (article_id,),
            ).fetchall()
        return [(str(row["name"]), str(row["type"])) for row in rows]

    # ------------------------------------------------------------------- events
    def upsert_event(self, event: EventRecord) -> None:
        now = to_iso()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO events (
                    id, title, summary, category, region, country, first_seen,
                    last_seen, article_count, significance, confidence, is_demo,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    summary = excluded.summary,
                    category = excluded.category,
                    region = excluded.region,
                    country = excluded.country,
                    first_seen = MIN(events.first_seen, excluded.first_seen),
                    last_seen = MAX(events.last_seen, excluded.last_seen),
                    article_count = excluded.article_count,
                    significance = excluded.significance,
                    confidence = excluded.confidence,
                    updated_at = excluded.updated_at
                """,
                (
                    event.id,
                    event.title,
                    event.summary,
                    event.category,
                    event.region,
                    event.country,
                    event.first_seen,
                    event.last_seen,
                    event.article_count,
                    event.significance,
                    event.confidence,
                    int(event.is_demo),
                    event.created_at or now,
                    event.updated_at or now,
                ),
            )

    def link_event_article(self, event_id: str, article_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO event_articles (event_id, article_id) VALUES (?, ?)",
                (event_id, article_id),
            )

    def list_events(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        category: str | None = None,
        include_demo: bool = True,
        limit: int = 100,
    ) -> list[EventRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if since:
            clauses.append("last_seen >= ?")
            params.append(since)
        if until:
            clauses.append("first_seen <= ?")
            params.append(until)
        if category:
            clauses.append("category = ?")
            params.append(category)
        if not include_demo:
            clauses.append("is_demo = 0")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM events {where} ORDER BY significance DESC, last_seen DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def get_event(self, event_id: str) -> EventRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return self._row_to_event(row) if row else None

    def event_articles(self, event_id: str, limit: int = 50) -> list[Article]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT a.* FROM articles a
                JOIN event_articles ea ON ea.article_id = a.id
                WHERE ea.event_id = ?
                ORDER BY COALESCE(a.published_at, a.fetched_at) DESC
                LIMIT ?
                """,
                (event_id, limit),
            ).fetchall()
        return [self._row_to_article(row) for row in rows]

    # ---------------------------------------------------------------- analyses
    def save_analysis(self, analysis: AnalysisRecord) -> None:
        now = to_iso()
        with self._connect() as connection:
            connection.execute(
                """
                DELETE FROM analyses
                WHERE kind = ?
                  AND COALESCE(article_id, '') = COALESCE(?, '')
                  AND COALESCE(event_id, '') = COALESCE(?, '')
                """,
                (analysis.kind, analysis.article_id, analysis.event_id),
            )
            connection.execute(
                """
                INSERT INTO analyses (
                    article_id, event_id, kind, payload, model, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis.article_id,
                    analysis.event_id,
                    analysis.kind,
                    json.dumps(analysis.payload, default=str),
                    analysis.model,
                    analysis.status,
                    analysis.created_at or now,
                    now,
                ),
            )

    def get_analysis(
        self, *, kind: str, article_id: str | None = None, event_id: str | None = None
    ) -> AnalysisRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM analyses
                WHERE kind = ?
                  AND COALESCE(article_id, '') = COALESCE(?, '')
                  AND COALESCE(event_id, '') = COALESCE(?, '')
                ORDER BY updated_at DESC LIMIT 1
                """,
                (kind, article_id, event_id),
            ).fetchone()
        if row is None:
            return None
        return AnalysisRecord(
            article_id=row["article_id"],
            event_id=row["event_id"],
            kind=row["kind"],
            payload=_load_dict(row["payload"]),
            model=row["model"],
            status=row["status"],
            created_at=row["created_at"],
        )

    def list_analyses(
        self, *, kind: str | None = None, event_id: str | None = None, limit: int = 100
    ) -> list[AnalysisRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if kind:
            clauses.append("kind = ?")
            params.append(kind)
        if event_id:
            clauses.append("event_id = ?")
            params.append(event_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM analyses {where} ORDER BY updated_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        return [
            AnalysisRecord(
                article_id=row["article_id"],
                event_id=row["event_id"],
                kind=row["kind"],
                payload=_load_dict(row["payload"]),
                model=row["model"],
                status=row["status"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    # ------------------------------------------------------------------ reports
    def save_report(self, report: ReportRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reports (
                    id, report_date, kind, title, markdown_path, html_path, pdf_path,
                    created_at, stats
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    report_date = excluded.report_date,
                    kind = excluded.kind,
                    title = excluded.title,
                    markdown_path = excluded.markdown_path,
                    html_path = excluded.html_path,
                    pdf_path = excluded.pdf_path,
                    stats = excluded.stats
                """,
                (
                    report.id,
                    report.report_date,
                    report.kind,
                    report.title,
                    report.markdown_path,
                    report.html_path,
                    report.pdf_path,
                    report.created_at,
                    json.dumps(report.stats, default=str),
                ),
            )

    def list_reports(self, *, limit: int = 60, kind: str | None = None) -> list[ReportRecord]:
        query = "SELECT * FROM reports"
        params: list[Any] = []
        if kind:
            query += " WHERE kind = ?"
            params.append(kind)
        query += " ORDER BY report_date DESC, created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._row_to_report(row) for row in rows]

    def get_report(self, report_id: str) -> ReportRecord | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return self._row_to_report(row) if row else None

    # ---------------------------------------------------------------- pipelines
    def start_pipeline_run(self, run_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO pipeline_runs (id, started_at, status, stats) "
                "VALUES (?, ?, 'running', '{}')",
                (run_id, to_iso()),
            )

    def finish_pipeline_run(
        self, run_id: str, *, status: str, stats: dict[str, Any], error: str | None = None
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE pipeline_runs
                SET finished_at = ?, status = ?, stats = ?, error = ?
                WHERE id = ?
                """,
                (to_iso(), status, json.dumps(stats, default=str), error, run_id),
            )

    def list_pipeline_runs(self, limit: int = 20) -> list[PipelineRun]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            PipelineRun(
                id=row["id"],
                started_at=row["started_at"],
                finished_at=row["finished_at"],
                status=row["status"],
                stats=_load_dict(row["stats"]),
                error=row["error"],
            )
            for row in rows
        ]

    # ---------------------------------------------------------------- analytics
    def stats(self, *, since: str | None = None) -> dict[str, Any]:
        since_date = since or to_iso(utcnow())
        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
            recent = connection.execute(
                "SELECT COUNT(*) AS n FROM articles WHERE COALESCE(published_at, fetched_at) >= ?",
                (since_date,),
            ).fetchone()["n"]
            demo = connection.execute(
                "SELECT COUNT(*) AS n FROM articles WHERE is_demo = 1"
            ).fetchone()["n"]
            by_category = connection.execute(
                "SELECT category, COUNT(*) AS n FROM articles GROUP BY category ORDER BY n DESC"
            ).fetchall()
            by_topic_rows = connection.execute(
                "SELECT topics FROM articles WHERE topics != '[]'"
            ).fetchall()
            by_source = connection.execute(
                """
                SELECT source_name, COUNT(*) AS n FROM articles
                GROUP BY source_name ORDER BY n DESC LIMIT 10
                """
            ).fetchall()
            by_country = connection.execute(
                """
                SELECT country, COUNT(*) AS n FROM articles
                WHERE country IS NOT NULL AND country != ''
                GROUP BY country ORDER BY n DESC LIMIT 15
                """
            ).fetchall()
            ai_counts = connection.execute(
                "SELECT ai_status, COUNT(*) AS n FROM articles GROUP BY ai_status"
            ).fetchall()
            events = connection.execute("SELECT COUNT(*) AS n FROM events").fetchone()["n"]
            reports = connection.execute("SELECT COUNT(*) AS n FROM reports").fetchone()["n"]
            sources = connection.execute("SELECT COUNT(*) AS n FROM sources").fetchone()["n"]

        topic_counts: dict[str, int] = {}
        for row in by_topic_rows:
            for topic in _load_list(row["topics"]):
                topic_counts[topic] = topic_counts.get(topic, 0) + 1

        return {
            "total_articles": int(total),
            "recent_articles": int(recent),
            "demo_articles": int(demo),
            "by_category": {row["category"]: int(row["n"]) for row in by_category},
            "by_topic": dict(sorted(topic_counts.items(), key=lambda kv: -kv[1])),
            "by_source": {row["source_name"]: int(row["n"]) for row in by_source},
            "by_country": {row["country"]: int(row["n"]) for row in by_country},
            "ai_status": {row["ai_status"]: int(row["n"]) for row in ai_counts},
            "events": int(events),
            "reports": int(reports),
            "sources": int(sources),
        }

    def daily_counts(self, days: int = 30, *, include_demo: bool = True) -> list[dict[str, Any]]:
        clause = "" if include_demo else "AND is_demo = 0"
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT substr(COALESCE(published_at, fetched_at), 1, 10) AS day,
                       COUNT(*) AS n
                FROM articles
                WHERE COALESCE(published_at, fetched_at) >= datetime('now', ?)
                {clause}
                GROUP BY day ORDER BY day
                """,
                (f"-{int(days)} days",),
            ).fetchall()
        return [{"day": row["day"], "count": int(row["n"])} for row in rows]

    def topic_counts(self, days: int = 30) -> dict[str, int]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT topics FROM articles
                WHERE COALESCE(published_at, fetched_at) >= datetime('now', ?)
                """,
                (f"-{int(days)} days",),
            ).fetchall()
        counts: dict[str, int] = {}
        for row in rows:
            for topic in _load_list(row["topics"]):
                counts[topic] = counts.get(topic, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: -kv[1]))

    def entity_counts(self, days: int = 30, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT e.name, e.type, COUNT(*) AS n
                FROM article_entities e
                JOIN articles a ON a.id = e.article_id
                WHERE COALESCE(a.published_at, a.fetched_at) >= datetime('now', ?)
                GROUP BY e.name, e.type
                ORDER BY n DESC LIMIT ?
                """,
                (f"-{int(days)} days", limit),
            ).fetchall()
        return [{"name": row["name"], "type": row["type"], "count": int(row["n"])} for row in rows]

    # ------------------------------------------------------------------ mappers
    @staticmethod
    def _row_to_source(row: sqlite3.Row) -> SourceRecord:
        return SourceRecord(
            id=row["id"],
            name=row["name"],
            category=row["category"],
            type=row["type"],
            url=row["url"],
            country=row["country"],
            topics=_load_list(row["topics"]),
            reliability=row["reliability"],
            status=row["status"],
            enabled=bool(row["enabled"]),
            last_checked=row["last_checked"],
            last_success=row["last_success"],
            consecutive_failures=int(row["consecutive_failures"]),
            notes=row["notes"],
        )

    @staticmethod
    def _row_to_article(row: sqlite3.Row) -> Article:
        return Article(
            id=row["id"],
            source_id=row["source_id"],
            source_name=row["source_name"],
            category=row["category"],
            title=row["title"],
            url=row["url"],
            canonical_url=row["canonical_url"],
            author=row["author"],
            published_at=row["published_at"],
            fetched_at=row["fetched_at"],
            summary=row["summary"],
            content=row["content"],
            language=row["language"],
            country=row["country"],
            region=row["region"],
            doi=row["doi"],
            journal=row["journal"],
            open_access=bool(row["open_access"]),
            full_text_url=row["full_text_url"],
            topics=_load_list(row["topics"]),
            relevance_score=float(row["relevance_score"]),
            ai_status=row["ai_status"],
            content_hash=row["content_hash"],
            is_demo=bool(row["is_demo"]),
            raw_metadata=_load_dict(row["raw_metadata"]),
        )

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> EventRecord:
        return EventRecord(
            id=row["id"],
            title=row["title"],
            summary=row["summary"],
            category=row["category"],
            region=row["region"],
            country=row["country"],
            first_seen=row["first_seen"],
            last_seen=row["last_seen"],
            article_count=int(row["article_count"]),
            significance=float(row["significance"]),
            confidence=row["confidence"],
            is_demo=bool(row["is_demo"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _row_to_report(row: sqlite3.Row) -> ReportRecord:
        return ReportRecord(
            id=row["id"],
            report_date=row["report_date"],
            kind=row["kind"],
            title=row["title"],
            markdown_path=row["markdown_path"],
            html_path=row["html_path"],
            pdf_path=row["pdf_path"],
            created_at=row["created_at"],
            stats=_load_dict(row["stats"]),
        )
