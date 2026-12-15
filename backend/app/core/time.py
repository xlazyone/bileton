"""Normalize timestamps read from supported database backends."""

from datetime import UTC, datetime


def as_utc(value: datetime) -> datetime:
    # SQLite returns naive values even for DateTime(timezone=True).
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
