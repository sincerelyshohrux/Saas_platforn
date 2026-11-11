from celery import shared_task

from . import partitions


@shared_task
def maintain_partitions() -> dict:
    return {"ensured": partitions.ensure_partitions(), "dropped": partitions.drop_old_partitions()}
