"""Date parsing and formatting helpers (timezone-aware, UTC by default)."""

from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

_ISO_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})"
    r"(?:[T ](?P<time>\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?)"
    r"(?P<tz>Z|[+-]\d{2}:?\d{2})?)?$"
)


#: Source metadata occasionally contains typo years (for example Crossref
#: records issued in 2116 or 2200). Dates far beyond the collection window are
#: treated as invalid instead of corrupting timelines and charts.
MAX_FUTURE_DAYS = 7


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def _plausible(moment: datetime | None) -> datetime | None:
    """Reject dates implausibly far in the future (bad source metadata)."""
    if moment is None:
        return None
    if moment > utcnow() + timedelta(days=MAX_FUTURE_DAYS):
        return None
    return moment


def to_iso(value: datetime | None = None) -> str:
    """ISO-8601 string in UTC."""
    moment = value or utcnow()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat()


def parse_datetime(value: Any) -> datetime | None:
    """Best-effort parse of feed timestamps, ISO strings and ``time.struct_time``."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return _plausible(value if value.tzinfo else value.replace(tzinfo=UTC))
    if isinstance(value, date):
        return _plausible(datetime(value.year, value.month, value.day, tzinfo=UTC))
    if isinstance(value, tuple) and len(value) >= 6:  # time.struct_time
        try:
            moment = datetime(
                value[0], value[1], value[2], value[3], value[4], value[5], tzinfo=UTC
            )
        except (TypeError, ValueError):
            return None
        return _plausible(moment)
    if isinstance(value, (int, float)):
        try:
            return _plausible(datetime.fromtimestamp(value, tz=UTC))
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    # RFC 822 / RFC 1123 (feedparser and many feeds)
    if "," in text or text[:3].isalpha():
        try:
            parsed = parsedate_to_datetime(text)
            return _plausible(parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC))
        except (TypeError, ValueError):
            pass

    match = _ISO_RE.match(text)
    if match:
        normalised = text.replace(" ", "T")
        if normalised.endswith("Z"):
            normalised = normalised[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(normalised)
            return _plausible(parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC))
        except ValueError:
            pass

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d %B %Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            candidate = datetime.strptime(text[: len(fmt) + 8].strip(), fmt)
            return _plausible(candidate.replace(tzinfo=UTC))
        except ValueError:
            continue
    return None


def struct_time_to_iso(value: Any) -> str | None:
    """Convert a feedparser ``published_parsed`` struct to ISO, if present."""
    parsed = parse_datetime(value)
    return to_iso(parsed) if parsed else None


def iso_days_ago(days: int) -> str:
    return to_iso(utcnow() - timedelta(days=days))


def date_range(start: date, end: date) -> list[date]:
    """Inclusive list of dates."""
    if end < start:
        return []
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def to_date(value: str | datetime | None) -> date | None:
    parsed = parse_datetime(value) if not isinstance(value, datetime) else value
    return parsed.date() if parsed else None


def humanize_age(value: str | datetime | None, *, now: datetime | None = None) -> str:
    """Return a short human-readable age such as ``3h`` or ``2d``."""
    parsed = parse_datetime(value) if not isinstance(value, datetime) else value
    if parsed is None:
        return "unknown"
    reference = now or utcnow()
    delta = reference - (parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC))
    seconds = max(int(delta.total_seconds()), 0)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def month_bounds(moment: date) -> tuple[date, date]:
    first = moment.replace(day=1)
    last_day = calendar.monthrange(moment.year, moment.month)[1]
    return first, moment.replace(day=last_day)
