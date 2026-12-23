import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel, TimeStampedModel
from apps.core.tokens import derive_token

from .registry import validate_manifest


class Locale(models.TextChoices):
    PL = "pl", "polski"
    EN = "en", "angielski"


class Occasion(models.TextChoices):
    BIRTHDAY = "birthday", "Urodziny"
    ANNIVERSARY = "anniversary", "Jubileusz pracy"
    WELCOME = "welcome", "Powitanie"
    HOLIDAY = "holiday", "Święta"
    THANKS = "thanks", "Podziękowanie"
    EVENT = "event", "Wydarzenie"


RECURRING_OCCASIONS = (Occasion.BIRTHDAY, Occasion.ANNIVERSARY)


class Template(TimeStampedModel):
    """A card design. Global catalogue, optionally dedicated to one company.

    Imported from the cards build (`registry.json`) with `manage.py sync_templates`.
    """

    code = models.SlugField("slug", max_length=60, unique=True)
    name = models.CharField("nazwa", max_length=120)
    occasion = models.CharField("okazja", max_length=20, choices=Occasion.choices)
    company = models.ForeignKey(
        "companies.Company",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="templates",
        verbose_name="tylko dla firmy",
    )
    is_active = models.BooleanField("aktywny", default=True)

    class Meta:
        verbose_name = "szablon"
        verbose_name_plural = "szablony"
        ordering = ["occasion", "name"]

    def __str__(self):
        return self.name

    @property
    def latest_version(self):
        return self.versions.filter(is_published=True).order_by("-version").first()


class TemplateVersion(TimeStampedModel):
    """Immutable once published: sent cards must never change under the recipient.

    `manifest` is the template's manifest.json (see cards/schema/manifest.schema.json).
    """

    template = models.ForeignKey(Template, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField("wersja")
    manifest = models.JSONField("manifest", validators=[validate_manifest])
    is_published = models.BooleanField("opublikowana", default=False)

    class Meta:
        verbose_name = "wersja szablonu"
        verbose_name_plural = "wersje szablonów"
        ordering = ["template", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["template", "version"], name="unique_template_version"),
        ]

    def __str__(self):
        return f"{self.template.name} v{self.version}"

    def clean(self):
        if self.pk:
            original = TemplateVersion.objects.get(pk=self.pk)
            if original.is_published and (original.manifest != self.manifest or not self.is_published):
                raise ValidationError("Opublikowanej wersji nie można zmieniać — utwórz nową wersję.")

    @property
    def ref(self) -> str:
        """Identifier used by the cards frontend, e.g. "birthday-confetti@1"."""
        return f"{self.template.code}@{self.version}"

    @property
    def features(self) -> dict:
        return self.manifest.get("features", {})

    @property
    def locales(self) -> list[str]:
        return self.manifest.get("locales", [Locale.PL])

    @property
    def backgrounds(self) -> list[str]:
        return self.manifest.get("brand", {}).get("backgrounds", [])

    @property
    def message_max_length(self) -> int | None:
        return self.manifest.get("fields", {}).get("message", {}).get("max_length")


class Campaign(TenantModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Szkic"
        AWAITING_PAYMENT = "awaiting_payment", "Czeka na płatność"
        PAID = "paid", "Opłacona"
        SENDING = "sending", "Wysyłka"
        SELECTION_OPEN = "selection_open", "Wybór prezentów"
        SELECTION_CLOSED = "selection_closed", "Wybór zamknięty"
        FULFILLING = "fulfilling", "Realizacja zamówień"
        DELIVERED = "delivered", "Dostarczona"
        ARCHIVED = "archived", "Zarchiwizowana"

    name = models.CharField("nazwa", max_length=200)
    occasion = models.CharField("okazja", max_length=20, choices=Occasion.choices)
    template_version = models.ForeignKey(
        TemplateVersion,
        on_delete=models.PROTECT,
        related_name="campaigns",
        verbose_name="wersja szablonu",
    )
    headline = models.CharField(
        "nagłówek",
        max_length=200,
        help_text="Możesz użyć: {first_name}, {years}, {position}, {department}.",
    )
    message = models.TextField("treść", max_length=2000)
    locale = models.CharField("język kartki", max_length=5, choices=Locale.choices, default=Locale.PL)
    sender_name = models.CharField("podpis", max_length=120, blank=True)
    status = models.CharField(
        "status", max_length=20, choices=Status.choices, default=Status.DRAFT, editable=False
    )
    is_recurring = models.BooleanField(
        "automatyczna",
        default=False,
        help_text="Kartki tworzone codziennie dla osób, które mają tego dnia okazję.",
    )
    price_tier = models.ForeignKey(
        "gifts.PriceTier",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="campaigns",
        verbose_name="półka prezentowa",
    )
    selection_deadline = models.DateField("termin wyboru prezentu", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="utworzył(a)",
    )
    sent_at = models.DateTimeField("rozpoczęcie wysyłki", null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "kampania"
        verbose_name_plural = "kampanie"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "status"])]

    def __str__(self):
        return self.name

    @property
    def has_gifts(self) -> bool:
        return self.price_tier_id is not None

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT

    @property
    def is_live(self) -> bool:
        """Links work (cards can be opened and signed)."""
        return self.status in LIVE_STATUSES

    def clean(self):
        self._validate_against_template()
        if self.is_recurring and self.occasion not in RECURRING_OCCASIONS:
            raise ValidationError(
                {"is_recurring": "Automatycznie można wysyłać tylko urodziny i jubileusze."}
            )
        if self.is_recurring and self.price_tier_id:
            raise ValidationError({"price_tier": "Kampanie automatyczne nie obsługują prezentów."})
        if self.price_tier_id and not self.selection_deadline:
            raise ValidationError({"selection_deadline": "Kampania z prezentem wymaga terminu wyboru."})
        if self.selection_deadline and self._state.adding and self.selection_deadline <= timezone.localdate():
            raise ValidationError({"selection_deadline": "Termin musi być w przyszłości."})

    def _validate_against_template(self):
        """A campaign may only use a template whose manifest covers its needs."""
        version = self.template_version if self.template_version_id else None
        if version is None:
            return
        errors = {}
        if self.price_tier_id and not version.features.get("gift_picker"):
            errors["price_tier"] = "Wybrany szablon nie obsługuje wyboru prezentu."
        if self.locale not in version.locales:
            errors["locale"] = "Wybrany szablon nie ma tej wersji językowej."
        limit = version.message_max_length
        if limit and len(self.message or "") > limit:
            errors["message"] = f"Ten szablon mieści maksymalnie {limit} znaków treści."
        if errors:
            raise ValidationError(errors)


LIVE_STATUSES = frozenset(
    {
        Campaign.Status.SENDING,
        Campaign.Status.SELECTION_OPEN,
        Campaign.Status.SELECTION_CLOSED,
        Campaign.Status.FULFILLING,
        Campaign.Status.DELIVERED,
        Campaign.Status.ARCHIVED,
    }
)


class CampaignTransition(models.Model):
    """Audit log of every status change."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="transitions")
    from_status = models.CharField(max_length=20, choices=Campaign.Status.choices)
    to_status = models.CharField(max_length=20, choices=Campaign.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "zmiana statusu"
        verbose_name_plural = "historia statusów"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.campaign}: {self.from_status} → {self.to_status}"


class Recipient(TenantModel):
    """One card for one person. The link token is derived, only its hash is stored."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="recipients")
    employee = models.ForeignKey(
        "people.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="recipients",
    )
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    sign_token_hash = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    personalization = models.JSONField("personalizacja", default=dict, blank=True)
    email = models.EmailField("e-mail", blank=True)
    occasion = models.CharField(max_length=20, choices=Occasion.choices)
    occasion_year = models.PositiveSmallIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField("link ważny do", null=True, blank=True)
    first_opened_at = models.DateTimeField("pierwsze otwarcie", null=True, blank=True)
    last_opened_at = models.DateTimeField("ostatnie otwarcie", null=True, blank=True)
    open_count = models.PositiveIntegerField("liczba otwarć", default=0)
    anonymized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "odbiorca"
        verbose_name_plural = "odbiorcy"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "employee"],
                condition=models.Q(occasion_year__isnull=True),
                name="unique_recipient_per_campaign",
            ),
            models.UniqueConstraint(
                fields=["employee", "occasion", "occasion_year"],
                condition=models.Q(occasion_year__isnull=False),
                name="unique_recipient_per_occasion_year",
            ),
        ]

    def __str__(self):
        return self.display_name or str(self.public_id)

    @property
    def display_name(self) -> str:
        return self.personalization.get("full_name") or self.personalization.get("first_name", "")

    @property
    def token(self) -> str:
        return derive_token("card", self.public_id)

    @property
    def sign_token(self) -> str:
        return derive_token("sign", self.public_id)

    @property
    def is_issued(self) -> bool:
        return self.token_hash is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= timezone.now()


class Signature(TenantModel):
    recipient = models.ForeignKey(Recipient, on_delete=models.CASCADE, related_name="signatures")
    author_name = models.CharField("autor", max_length=80)
    message = models.TextField("życzenia", max_length=500)
    is_hidden = models.BooleanField("ukryty", default=False)

    class Meta:
        verbose_name = "podpis"
        verbose_name_plural = "podpisy"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author_name} → {self.recipient}"


class OpenEvent(models.Model):
    """Raw open events, kept 90 days. Aggregates live on Recipient."""

    recipient = models.ForeignKey(Recipient, on_delete=models.CASCADE, related_name="open_events")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "otwarcie"
        verbose_name_plural = "otwarcia"

    def __str__(self):
        return f"{self.recipient_id} @ {self.created_at:%Y-%m-%d %H:%M}"
