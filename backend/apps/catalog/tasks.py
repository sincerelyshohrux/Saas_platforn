from celery import shared_task

from . import services


@shared_task(acks_late=True)
def process_import(job_id: str) -> str | None:
    job = services.run_import(job_id)
    return job.status if job else None
