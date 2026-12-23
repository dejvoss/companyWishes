from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from apps.core.models import TenantModel


class Invoice(TenantModel):
    """Prepayment invoice for a campaign. Issued in Fakturownia → KSeF."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Szkic"
        ISSUING = "issuing", "Wystawianie"
        ISSUED = "issued", "Wystawiona"
        FAILED = "failed", "Błąd wystawienia"
        CANCELLED = "cancelled", "Anulowana"

    campaign = models.ForeignKey("cards.Campaign", on_delete=models.PROTECT, related_name="invoices")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    description = models.CharField("pozycja", max_length=255)
    quantity = models.PositiveIntegerField("ilość", validators=[MinValueValidator(1)])
    unit_net = models.DecimalField("cena jedn. netto", max_digits=12, decimal_places=2)
    vat_rate = models.DecimalField("VAT %", max_digits=4, decimal_places=2, default=Decimal("23"))
    number = models.CharField("numer", max_length=64, blank=True)
    remote_id = models.CharField("ID w Fakturowni", max_length=64, blank=True)
    ksef_number = models.CharField("numer KSeF", max_length=64, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        verbose_name = "faktura"
        verbose_name_plural = "faktury"
        ordering = ["-created_at"]

    def __str__(self):
        return self.number or f"Faktura #{self.pk} (szkic)"

    @property
    def external_id(self) -> str:
        return f"OFN-INV-{self.pk}"

    @property
    def total_net(self) -> Decimal:
        return (self.unit_net * self.quantity).quantize(Decimal("0.01"))

    @property
    def total_gross(self) -> Decimal:
        return (self.total_net * (1 + self.vat_rate / 100)).quantize(Decimal("0.01"))

    @property
    def paid_amount(self) -> Decimal:
        return self.payments.aggregate(total=Sum("amount"))["total"] or Decimal("0")


class Payment(TenantModel):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(
        "kwota brutto", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    received_at = models.DateField("data wpływu")
    reference = models.CharField("tytuł / referencja", max_length=200, blank=True)

    class Meta:
        verbose_name = "płatność"
        verbose_name_plural = "płatności"
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.amount} zł ({self.received_at})"
