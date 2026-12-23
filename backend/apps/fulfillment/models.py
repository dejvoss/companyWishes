from django.db import models

from apps.core.models import TenantModel, TimeStampedModel


class Order(TenantModel):
    """One gift package ordered from a supplier. Outbox-style state machine:

    pending → submitting → sent → confirmed
                   └──────→ failed (manual queue in the admin, no endless retries)
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Oczekuje"
        SUBMITTING = "submitting", "Wysyłanie do hurtowni"
        SENT = "sent", "Przekazane"
        CONFIRMED = "confirmed", "Potwierdzone"
        FAILED = "failed", "Błąd — wymaga akcji"

    campaign = models.ForeignKey("cards.Campaign", on_delete=models.PROTECT, related_name="orders")
    selection = models.OneToOneField("gifts.Selection", on_delete=models.PROTECT, related_name="order")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    # Snapshot — kept 5 years for tax purposes (without the address).
    product_name = models.CharField(max_length=200)
    product_sku = models.CharField(max_length=100)
    supplier_name = models.CharField(max_length=150)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2)
    remote_id = models.CharField("ID w BaseLinkerze", max_length=64, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "zamówienie"
        verbose_name_plural = "zamówienia"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "updated_at"])]

    def __str__(self):
        return f"{self.external_id} — {self.product_name}"

    @property
    def external_id(self) -> str:
        """Idempotency key passed to the external system."""
        return f"OFN-{self.pk}"


class Shipment(TimeStampedModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="shipments")
    carrier = models.CharField("przewoźnik", max_length=50, blank=True)
    tracking_number = models.CharField("numer przesyłki", max_length=100)
    status = models.CharField("status", max_length=50, blank=True)
    delivered_at = models.DateTimeField("doręczono", null=True, blank=True)

    class Meta:
        verbose_name = "przesyłka"
        verbose_name_plural = "przesyłki"
        constraints = [
            models.UniqueConstraint(fields=["order", "tracking_number"], name="unique_shipment"),
        ]

    def __str__(self):
        return self.tracking_number
