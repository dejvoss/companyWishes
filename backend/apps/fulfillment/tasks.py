from celery import shared_task

from . import services
from .clients import FulfillmentError
from .models import Order


@shared_task(
    acks_late=True,
    autoretry_for=(FulfillmentError,),
    retry_backoff=120,
    retry_backoff_max=3600,
    max_retries=services.MAX_TRANSIENT_ATTEMPTS,
)
def submit_order(order_id: int) -> None:
    services.submit_order(order_id)


@shared_task
def dispatch_pending_orders() -> int:
    """Outbox relay for orders + move stuck ones to the manual queue."""
    services.fail_stuck_orders()
    ids = list(Order.objects.filter(status=Order.Status.PENDING).values_list("pk", flat=True)[:500])
    for pk in ids:
        submit_order.delay(pk)
    return len(ids)


@shared_task(acks_late=True)
def sync_shipments() -> int:
    return services.sync_shipments()
