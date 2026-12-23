from celery import shared_task
from django.core.cache import cache
from django.utils import timezone

from .retention import apply_retention as _apply_retention

HEARTBEAT_KEY = "beat:heartbeat"


@shared_task(acks_late=True)
def apply_retention() -> dict:
    return _apply_retention()


@shared_task
def heartbeat() -> None:
    """Proves beat → broker → worker works end to end (see `check_health`)."""
    cache.set(HEARTBEAT_KEY, timezone.now().timestamp(), timeout=None)
