"""Работа со временем в домене."""

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Возвращает текущее время в UTC (timezone-aware)."""
    return datetime.now(UTC)
