import datetime
import logging

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.cards.models import Campaign, Recipient
from apps.notifications import services as notifications

from .models import Product, Selection

logger = logging.getLogger(__name__)


class SelectionError(ValidationError):
    pass


def available_products(tier):
    return (
        Product.objects.filter(tier=tier, is_archived=False, supplier__is_active=True)
        .select_related("supplier")
        .order_by("name")
    )


def default_product(tier) -> Product | None:
    return available_products(tier).filter(is_default=True).first()


def selection_is_open(campaign: Campaign) -> bool:
    return (
        campaign.status == Campaign.Status.SELECTION_OPEN
        and campaign.selection_deadline is not None
        and timezone.localdate() <= campaign.selection_deadline
    )


@transaction.atomic
def new_product_version(product: Product, **changes) -> Product:
    """Price/supplier/content change → new version; the old one is archived.

    Past selections and orders keep pointing at (and snapshotting) the old row.
    """
    product = Product.objects.select_for_update().get(pk=product.pk)
    was_default = product.is_default
    Product.objects.filter(pk=product.pk).update(is_archived=True, is_default=False)
    product.pk = None
    product._state.adding = True
    product.version += 1
    product.is_archived = False
    product.is_default = was_default
    for name, value in changes.items():
        setattr(product, name, value)
    product.full_clean()
    product.save()
    return product


def _snapshot(product: Product, campaign: Campaign) -> dict:
    return {
        "product": product,
        "product_name": product.name,
        "product_sku": product.sku,
        "supplier_name": product.supplier.name,
        "purchase_price": product.purchase_price,
        "sale_price": campaign.price_tier.price,
    }


def select_gift(recipient: Recipient, *, product_id: int, address: dict) -> Selection:
    """Create or change the employee's choice until the deadline.

    Every address change e-mails the employee: the link could have been forwarded.
    """
    campaign = recipient.campaign
    if not selection_is_open(campaign) or recipient.is_expired:
        raise SelectionError("Wybór prezentu jest już zamknięty.")
    product = available_products(campaign.price_tier).filter(pk=product_id).first()
    if product is None:
        raise SelectionError("Ten prezent nie jest dostępny.")

    with transaction.atomic():
        existing = Selection.objects.select_for_update().filter(recipient=recipient).first()
        previous_address = existing.address_tuple() if existing else None
        selection = existing or Selection(company=recipient.company, recipient=recipient)
        for name, value in {**_snapshot(product, campaign), **address}.items():
            setattr(selection, name, value)
        selection.is_default = False
        selection.full_clean(exclude=["company", "recipient", "product"])
        selection.save()

        if previous_address is not None and previous_address != selection.address_tuple():
            _notify_address_change(recipient)
    return selection


def _notify_address_change(recipient: Recipient) -> None:
    email = recipient.email or (recipient.employee.email if recipient.employee else "")
    if not email:
        return
    stamp = timezone.now().strftime("%Y%m%d%H%M%S%f")
    notifications.queue(
        company=recipient.company,
        kind=notifications.Kind.ADDRESS_CHANGED,
        to=email,
        context={"recipient_id": recipient.pk},
        idempotency_key=f"address-changed:{recipient.pk}:{stamp}",
    )


def assign_default_selections(campaign: Campaign) -> int:
    """After the deadline: everyone without a choice gets the tier's default
    product, shipped to the company office. Only recipients without a Selection."""
    product = default_product(campaign.price_tier)
    if product is None:
        raise ValidationError("Półka nie ma produktu domyślnego — ustaw go w katalogu.")
    company = campaign.company
    if not (company.office_street and company.office_postal_code and company.office_city):
        raise ValidationError("Uzupełnij adres biura firmy dla prezentów domyślnych.")
    recipients = campaign.recipients.filter(
        selection__isnull=True, token_hash__isnull=False, anonymized_at__isnull=True
    )
    selections = [
        Selection(
            company=company,
            recipient=recipient,
            is_default=True,
            full_name=f"{recipient.display_name} (biuro)"[:150],
            street=company.office_street,
            postal_code=company.office_postal_code,
            city=company.office_city,
            **_snapshot(product, campaign),
        )
        for recipient in recipients
    ]
    Selection.objects.bulk_create(selections, batch_size=500)
    return len(selections)


def close_expired_selections(today: datetime.date | None = None) -> int:
    from apps.cards.services import TransitionError, transition

    today = today or timezone.localdate()
    closed = 0
    for campaign in Campaign.objects.filter(
        status=Campaign.Status.SELECTION_OPEN, selection_deadline__lt=today
    ):
        try:
            transition(campaign, Campaign.Status.SELECTION_CLOSED, note="deadline (beat)")
            closed += 1
        except TransitionError, ValidationError:
            # e.g. no default product — logged to Sentry, retried by tomorrow's beat
            logger.exception("cannot close selection for %s", campaign.pk)
    return closed


def anonymize_delivered_addresses() -> int:
    """Shipping addresses are kept 60 days after delivery (complaints), then scrubbed."""
    cutoff = timezone.now() - datetime.timedelta(days=settings.RETENTION_SHIPPING_ADDRESS_DAYS)
    return Selection.objects.filter(
        address_anonymized_at__isnull=True,
        order__shipments__delivered_at__lt=cutoff,
    ).update(
        full_name="[usunięto]",
        street="[usunięto]",
        postal_code="00-000",
        city="[usunięto]",
        phone="",
        address_anonymized_at=timezone.now(),
    )
