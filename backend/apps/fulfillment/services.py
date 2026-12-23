import datetime
import logging

from django.db import transaction
from django.utils import timezone

from apps.cards.models import Campaign
from apps.gifts.models import Product, Selection

from .clients import FulfillmentError, PermanentFulfillmentError, UnknownOutcomeError, get_client
from .models import Order, Shipment

logger = logging.getLogger(__name__)

MAX_TRANSIENT_ATTEMPTS = 5
STUCK_SUBMITTING_AFTER = datetime.timedelta(minutes=30)


def _enqueue(order_ids) -> None:
    from .tasks import submit_order

    ids = list(order_ids)
    transaction.on_commit(lambda: [submit_order.delay(pk) for pk in ids])


def create_orders(campaign: Campaign) -> int:
    """One order per selection. Idempotent: selections with an order are skipped."""
    selections = Selection.objects.filter(recipient__campaign=campaign, order__isnull=True).select_related(
        "recipient"
    )
    orders = Order.objects.bulk_create(
        [
            Order(
                company=campaign.company,
                campaign=campaign,
                selection=s,
                product_name=s.product_name,
                product_sku=s.product_sku,
                supplier_name=s.supplier_name,
                purchase_price=s.purchase_price,
                sale_price=s.sale_price,
            )
            for s in selections
        ],
        batch_size=500,
    )
    _enqueue(o.pk for o in orders)
    return len(orders)


def submit_order(order_id: int) -> None:
    """Send one order to the supplier. Exactly-once as far as we can tell:

    the row is flipped to SUBMITTING and committed *before* the remote call.
    If the worker dies mid-call the order stays SUBMITTING and is later moved
    to FAILED for a human to check — it is never blindly resent.
    """
    with transaction.atomic():
        order = (
            Order.objects.select_for_update(skip_locked=True)
            .filter(pk=order_id, status=Order.Status.PENDING)
            .first()
        )
        if order is None:
            return
        order.status = Order.Status.SUBMITTING
        order.attempts += 1
        order.save(update_fields=["status", "attempts", "updated_at"])

    order = Order.objects.select_related("selection").get(pk=order_id)
    try:
        remote_id = get_client().submit_order(order)
    except (PermanentFulfillmentError, UnknownOutcomeError) as exc:
        _mark(order, Order.Status.FAILED, error=exc)
        return
    except FulfillmentError as exc:
        final = order.attempts >= MAX_TRANSIENT_ATTEMPTS
        _mark(order, Order.Status.FAILED if final else Order.Status.PENDING, error=exc)
        if not final:
            raise
        return
    order.remote_id = remote_id
    order.submitted_at = timezone.now()
    order.last_error = ""
    order.status = Order.Status.SENT
    order.save(update_fields=["remote_id", "submitted_at", "last_error", "status", "updated_at"])


def _mark(order: Order, status: str, *, error: Exception) -> None:
    order.status = status
    order.last_error = f"{type(error).__name__}: {error}"[:2000]
    order.save(update_fields=["status", "last_error", "updated_at"])
    if status == Order.Status.FAILED:
        logger.error("order %s failed: %s", order.external_id, order.last_error)


def fail_stuck_orders() -> int:
    cutoff = timezone.now() - STUCK_SUBMITTING_AFTER
    return Order.objects.filter(status=Order.Status.SUBMITTING, updated_at__lt=cutoff).update(
        status=Order.Status.FAILED,
        last_error="Nieznany wynik wysyłki — sprawdź w BaseLinkerze (extra_field_1 = ID zamówienia).",
    )


@transaction.atomic
def replace_product(order: Order, product: Product) -> Order:
    """Manual queue action: swap an unavailable product for an equivalent one
    from the same price tier. The sale price stays — the company bought a tier."""
    order = Order.objects.select_for_update().select_related("selection").get(pk=order.pk)
    if order.status != Order.Status.FAILED:
        raise ValueError("Podmiana możliwa tylko dla zamówień z błędem.")
    if product.is_archived or product.tier_id != order.selection.product.tier_id:
        raise ValueError("Produkt musi być aktywny i z tej samej półki cenowej.")
    selection = order.selection
    selection.product = product
    selection.product_name = order.product_name = product.name
    selection.product_sku = order.product_sku = product.sku
    selection.supplier_name = order.supplier_name = product.supplier.name
    selection.purchase_price = order.purchase_price = product.purchase_price
    selection.save()
    order.status = Order.Status.PENDING
    order.attempts = 0
    order.last_error = ""
    order.save()
    _enqueue([order.pk])
    return order


def retry_order(order: Order) -> None:
    """Manual: re-queue a failed order after checking it was not created remotely."""
    updated = Order.objects.filter(pk=order.pk, status=Order.Status.FAILED).update(
        status=Order.Status.PENDING, attempts=0, updated_at=timezone.now()
    )
    if updated:
        _enqueue([order.pk])


def sync_shipments() -> int:
    """Hourly: pull tracking numbers and statuses; overwrite, never append blindly."""
    from apps.cards.services import TransitionError, transition

    client = get_client()
    touched_campaigns = set()
    synced = 0
    orders = Order.objects.filter(status__in=[Order.Status.SENT, Order.Status.CONFIRMED]).exclude(
        shipments__delivered_at__isnull=False
    )
    for order in orders.iterator():
        try:
            infos = client.shipments(order)
        except FulfillmentError:
            logger.warning("shipment sync failed for %s", order.external_id, exc_info=True)
            continue
        for info in infos:
            Shipment.objects.update_or_create(
                order=order,
                tracking_number=info.tracking_number,
                defaults={
                    "carrier": info.carrier,
                    "status": info.status,
                    "delivered_at": timezone.now() if info.delivered else None,
                },
            )
            synced += 1
        if infos and order.status == Order.Status.SENT:
            order.status = Order.Status.CONFIRMED
            order.save(update_fields=["status", "updated_at"])
        touched_campaigns.add(order.campaign_id)

    for campaign in Campaign.objects.filter(pk__in=touched_campaigns, status=Campaign.Status.FULFILLING):
        undelivered = campaign.orders.exclude(shipments__delivered_at__isnull=False).exists()
        if not undelivered:
            try:
                transition(campaign, Campaign.Status.DELIVERED, note="wszystkie paczki doręczone")
            except TransitionError:
                logger.exception("cannot mark campaign %s delivered", campaign.pk)
    return synced
