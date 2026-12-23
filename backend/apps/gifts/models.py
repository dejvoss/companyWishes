import uuid

from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

from apps.core.models import TenantModel, TimeStampedModel

postal_code_validator = RegexValidator(r"^\d{2}-\d{3}$", "Kod pocztowy w formacie 00-000.")
phone_validator = RegexValidator(r"^\+?[0-9 ]{9,15}$", "Podaj poprawny numer telefonu.")


class PriceTier(TimeStampedModel):
    """What the company buys: "a 250 zł gift", not a specific product."""

    name = models.CharField("nazwa", max_length=100)
    price = models.DecimalField(
        "cena netto za paczkę",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    is_active = models.BooleanField("aktywna", default=True)

    class Meta:
        verbose_name = "półka cenowa"
        verbose_name_plural = "półki cenowe"
        ordering = ["price"]

    def __str__(self):
        return f"{self.name} ({self.price} zł)"


class Supplier(TimeStampedModel):
    """One package = one supplier (one shipment). API credentials live in env, not here."""

    name = models.CharField("nazwa", max_length=150)
    code = models.SlugField("kod", unique=True)
    is_active = models.BooleanField("aktywny", default=True)

    class Meta:
        verbose_name = "dostawca"
        verbose_name_plural = "dostawcy"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(TimeStampedModel):
    """Versioned: a change of price or supplier creates a new row; the old one is archived."""

    family = models.UUIDField("rodzina", default=uuid.uuid4, db_index=True, editable=False)
    version = models.PositiveIntegerField("wersja", default=1, editable=False)
    tier = models.ForeignKey(PriceTier, on_delete=models.PROTECT, related_name="products")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="products")
    name = models.CharField("nazwa", max_length=200)
    description = models.TextField("opis", max_length=1000, blank=True)
    sku = models.CharField("SKU", max_length=100)
    purchase_price = models.DecimalField(
        "cena zakupu netto", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    image = models.ImageField("zdjęcie", upload_to="products/", blank=True)
    is_default = models.BooleanField(
        "domyślny w półce", default=False, help_text="Dla osób, które nie wybiorą do terminu."
    )
    is_archived = models.BooleanField("zarchiwizowany", default=False)

    class Meta:
        verbose_name = "produkt"
        verbose_name_plural = "produkty"
        ordering = ["tier", "name"]
        constraints = [
            models.UniqueConstraint(fields=["family", "version"], name="unique_product_version"),
            models.UniqueConstraint(
                fields=["tier"],
                condition=models.Q(is_default=True, is_archived=False),
                name="one_default_product_per_tier",
            ),
        ]

    def __str__(self):
        return f"{self.name} (v{self.version})"


class Selection(TenantModel):
    """The employee's choice + shipping address, with a snapshot of the product."""

    recipient = models.OneToOneField("cards.Recipient", on_delete=models.CASCADE, related_name="selection")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="selections")
    is_default = models.BooleanField("przydzielony automatycznie", default=False)
    # Snapshot at the moment of choice — the catalogue changes monthly.
    product_name = models.CharField(max_length=200)
    product_sku = models.CharField(max_length=100)
    supplier_name = models.CharField(max_length=150)
    purchase_price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2)
    # Shipping address — anonymised 60 days after delivery.
    full_name = models.CharField("imię i nazwisko", max_length=150)
    street = models.CharField("ulica i numer", max_length=200)
    postal_code = models.CharField("kod pocztowy", max_length=6, validators=[postal_code_validator])
    city = models.CharField("miejscowość", max_length=100)
    phone = models.CharField("telefon", max_length=20, blank=True, validators=[phone_validator])
    address_anonymized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "wybór prezentu"
        verbose_name_plural = "wybory prezentów"

    def __str__(self):
        return f"{self.product_name} → {self.full_name}"

    ADDRESS_FIELDS = ("full_name", "street", "postal_code", "city", "phone")

    def address_tuple(self):
        return tuple(getattr(self, f) for f in self.ADDRESS_FIELDS)
