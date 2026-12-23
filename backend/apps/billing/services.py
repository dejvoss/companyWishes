from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.cards.models import Campaign

from .clients import InvoicingError, get_client
from .models import Invoice, Payment


def campaign_quantity(campaign: Campaign) -> int:
    return campaign.recipients.count()


@transaction.atomic
def create_prepayment_invoice(campaign: Campaign, *, unit_net: Decimal | None = None) -> Invoice:
    """Draft invoice for a campaign awaiting payment; issued asynchronously."""
    if campaign.status != Campaign.Status.AWAITING_PAYMENT:
        raise ValueError("Fakturę zaliczkową wystawia się dla kampanii czekającej na płatność.")
    if unit_net is None:
        if not campaign.price_tier:
            raise ValueError("Podaj cenę jednostkową (kampania bez półki prezentowej).")
        unit_net = campaign.price_tier.price
    invoice = Invoice.objects.create(
        company=campaign.company,
        campaign=campaign,
        description=f"Paczki prezentowe / kartki — {campaign.name}"[:255],
        quantity=max(campaign_quantity(campaign), 1),
        unit_net=unit_net,
        vat_rate=Decimal(settings.INVOICE_VAT_RATE),
    )
    from .tasks import issue_invoice

    transaction.on_commit(lambda: issue_invoice.delay(invoice.pk))
    return invoice


def issue_invoice(invoice_id: int) -> None:
    """Idempotent: DRAFT → ISSUING (committed) → ISSUED. Unknown outcome → FAILED
    (checked by a human in Fakturownia by `oid`), never double-issued."""
    with transaction.atomic():
        invoice = (
            Invoice.objects.select_for_update(skip_locked=True)
            .filter(pk=invoice_id, status=Invoice.Status.DRAFT)
            .first()
        )
        if invoice is None:
            return
        invoice.status = Invoice.Status.ISSUING
        invoice.save(update_fields=["status", "updated_at"])
    invoice = Invoice.objects.select_related("company").get(pk=invoice_id)
    try:
        issued = get_client().issue(invoice)
    except InvoicingError as exc:
        invoice.status = Invoice.Status.FAILED
        invoice.last_error = str(exc)[:2000]
        invoice.save(update_fields=["status", "last_error", "updated_at"])
        return
    invoice.remote_id, invoice.number = issued.remote_id, issued.number
    invoice.status = Invoice.Status.ISSUED
    invoice.issued_at = timezone.now()
    invoice.save(update_fields=["remote_id", "number", "status", "issued_at", "updated_at"])


def prepayment_satisfied(campaign: Campaign) -> bool:
    """Prepayment rule enforced in code, not only in the contract."""
    invoices = campaign.invoices.exclude(status=Invoice.Status.CANCELLED)
    due = sum((i.total_gross for i in invoices), Decimal("0"))
    if due <= 0:
        return False
    paid = Payment.objects.filter(invoice__in=invoices).aggregate(t=Sum("amount"))["t"] or 0
    return paid >= due * Decimal(settings.PREPAYMENT_MIN_RATIO)


@transaction.atomic
def register_payment(invoice: Invoice, *, amount: Decimal, received_at, reference="", actor=None):
    """Record a bank transfer; flips the campaign to PAID once prepaid."""
    from apps.cards.services import transition

    payment = Payment.objects.create(
        company=invoice.company,
        invoice=invoice,
        amount=amount,
        received_at=received_at,
        reference=reference,
    )
    campaign = invoice.campaign
    if campaign.status == Campaign.Status.AWAITING_PAYMENT and prepayment_satisfied(campaign):
        transition(campaign, Campaign.Status.PAID, actor=actor, note=f"płatność {amount} zł")
    return payment
