import datetime

from celery import shared_task
from django.utils import timezone

from .models import Message
from .services import deliver


@shared_task(
    acks_late=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=3600,
    max_retries=4,
)
def send_message(message_id: int) -> None:
    deliver(message_id)


@shared_task
def dispatch_pending_messages() -> int:
    """Outbox relay: re-enqueue pending messages whose task was lost (Redis
    gives no delivery guarantee). Only messages older than a few minutes, so
    freshly queued ones are not doubled up."""
    cutoff = timezone.now() - datetime.timedelta(minutes=5)
    ids = list(
        Message.objects.filter(status=Message.Status.PENDING, updated_at__lt=cutoff).values_list(
            "pk", flat=True
        )[:500]
    )
    for pk in ids:
        send_message.delay(pk)
    return len(ids)
