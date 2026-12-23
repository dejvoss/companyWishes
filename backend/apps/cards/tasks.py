from celery import shared_task

from . import services


@shared_task(acks_late=True)
def create_occasion_cards() -> int:
    """Idempotent: unique (employee, occasion, year) prevents duplicates."""
    return services.create_occasion_cards()
