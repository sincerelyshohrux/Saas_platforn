"""Day/month boundaries are always computed in Asia/Tashkent; the DB stores UTC."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TASHKENT = ZoneInfo("Asia/Tashkent")


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=TASHKENT)


def day_end_exclusive(day: date) -> datetime:
    return day_start(day + timedelta(days=1))
