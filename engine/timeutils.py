"""Timezone-aware ISO timestamp parsing, boundary checks, and IST formatting."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

IST = timezone(timedelta(hours=5, minutes=30))


def parse_ts(value: str) -> datetime:
    """Parse an ISO-8601 timestamp string and require an explicit UTC offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected non-empty timestamp string, got {value!r}")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Timestamp must include explicit UTC offset: {value!r}")
    return dt


def format_ist(dt: datetime) -> str:
    """Format a timezone-aware datetime in India Standard Time to the minute."""
    return dt.astimezone(IST).strftime("%Y-%m-%dT%H:%M+05:30")


def format_ist_12h(dt: datetime) -> str:
    """Format a timezone-aware datetime in 12-hour India Standard Time (no 24-hour ambiguity)."""
    ist_dt = dt.astimezone(IST)
    day = str(ist_dt.day)
    hour = str(ist_dt.hour % 12 or 12)
    ampm = "AM" if ist_dt.hour < 12 else "PM"
    return f"{day} {ist_dt.strftime('%b %Y')}, {hour}:{ist_dt.strftime('%M')} {ampm} IST"


def is_visible(record_at: datetime, question_at: datetime) -> bool:
    """Start times are inclusive: visible when record_at <= question_at."""
    return record_at <= question_at


def is_before_exclusive(dt: datetime, boundary: datetime) -> bool:
    """End times, revocations, and booking cut-offs are exclusive: dt < boundary."""
    return dt < boundary


def is_effective_window(
    recorded_at: datetime,
    effective_at: datetime,
    question_at: datetime,
    access_ends: Optional[datetime] = None,
) -> bool:
    """Return True if recorded and effective by question_at, and not past access_ends."""
    if recorded_at > question_at or effective_at > question_at:
        return False
    if access_ends is not None and question_at >= access_ends:
        return False
    return True
