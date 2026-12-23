from celery import shared_task

from . import services


@shared_task(acks_late=True)
def close_expired_selections() -> int:
    return services.close_expired_selections()
