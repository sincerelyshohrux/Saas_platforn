from celery import shared_task

from . import pipeline


@shared_task
def process_dirty_days() -> int:
    return pipeline.process_dirty_days()


@shared_task
def recompute_recent_days(days: int = 3) -> int:
    queued = pipeline.mark_recent_days(days)
    pipeline.process_dirty_days(limit=100_000)
    return queued
