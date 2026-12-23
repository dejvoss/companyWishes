from django.db import models

from apps.core.models import TimeStampedModel


class Kind(models.TextChoices):
    CARD_LINK = "card_link", "Link do kartki"
    ADDRESS_CHANGED = "address_changed", "Zmiana adresu wysyłki"


class Message(TimeStampedModel):
    """Outbox record. The row is written in the business transaction; a task
    sends it afterwards. The body is rendered at send time from `context`
    (ids only), so no link tokens or duplicated PII sit in this table."""

    class Status(models.TextChoices):
        PENDING = "pending", "Oczekuje"
        SENT = "sent", "Wysłana"
        FAILED = "failed", "Błąd"

    company = models.ForeignKey(
        "companies.Company", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    to = models.EmailField()
    context = models.JSONField(default=dict)
    idempotency_key = models.CharField(max_length=200, unique=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "wiadomość"
        verbose_name_plural = "wiadomości (outbox)"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.get_kind_display()} → {self.to}"
