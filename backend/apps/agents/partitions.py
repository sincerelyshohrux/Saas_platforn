"""Monthly partitions of agents_agentlocation (UTC month boundaries)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

from django.db import connection
from django.utils import timezone

PARENT = "agents_agentlocation"
NAME_RE = re.compile(rf"^{PARENT}_y(\d{{4}})m(\d{{2}})$")
RETENTION_DAYS = 90
LOCK_KEY = 7302


def partition_name(year: int, month: int) -> str:
    return f"{PARENT}_y{year:04d}m{month:02d}"


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def ensure_partition(year: int, month: int) -> str:
    """Create the month's partition if missing (safe to call concurrently and repeatedly)."""
    name = partition_name(year, month)
    next_year, next_month = _next_month(year, month)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_KEY, year * 100 + month])
        cursor.execute(
            f"CREATE TABLE IF NOT EXISTS {name} PARTITION OF {PARENT} "  # noqa: S608 - names are generated
            f"FOR VALUES FROM ('{year:04d}-{month:02d}-01 00:00:00+00') "
            f"TO ('{next_year:04d}-{next_month:02d}-01 00:00:00+00')"
        )
    return name


def ensure_partitions(months_ahead: int = 2, *, now: datetime | None = None) -> list[str]:
    """Previous month (late pings), the current one and `months_ahead` more."""
    now = now or timezone.now()
    year, month = now.year, now.month
    previous = (year - 1, 12) if month == 1 else (year, month - 1)
    names = [ensure_partition(*previous)]
    for _ in range(months_ahead + 1):
        names.append(ensure_partition(year, month))
        year, month = _next_month(year, month)
    return names


def existing_partitions() -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
            "JOIN pg_class p ON p.oid = i.inhparent WHERE p.relname = %s ORDER BY c.relname",
            [PARENT],
        )
        return [row[0] for row in cursor.fetchall()]


def drop_old_partitions(retention_days: int = RETENTION_DAYS, *, now: datetime | None = None) -> list[str]:
    """Drop partitions that end before the retention window starts."""
    cutoff = (now or timezone.now()) - timedelta(days=retention_days)
    dropped = []
    for name in existing_partitions():
        match = NAME_RE.match(name)
        if not match:
            continue
        end_year, end_month = _next_month(int(match[1]), int(match[2]))
        if datetime(end_year, end_month, 1, tzinfo=UTC) <= cutoff:
            with connection.cursor() as cursor:
                cursor.execute(f"DROP TABLE IF EXISTS {name}")  # noqa: S608 - name matched NAME_RE
            dropped.append(name)
    return dropped


def month_of(moment: datetime) -> date:
    moment = moment.astimezone(UTC)
    return date(moment.year, moment.month, 1)
