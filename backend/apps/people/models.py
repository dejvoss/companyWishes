import calendar
import datetime

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Employee(TenantModel):
    """A company's employee or business contact.

    The birth *year* is never stored: it reveals age (GDPR, see docs/IDEA.md).
    """

    external_id = models.CharField(
        "identyfikator", max_length=254, help_text="E-mail lub ID z systemu HR — klucz importu CSV."
    )
    first_name = models.CharField("imię", max_length=100)
    last_name = models.CharField("nazwisko", max_length=100, blank=True)
    email = models.EmailField("e-mail", blank=True)
    position = models.CharField("stanowisko", max_length=150, blank=True)
    department = models.CharField("dział", max_length=150, blank=True)
    birth_day = models.PositiveSmallIntegerField(
        "dzień urodzin",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(31)],
    )
    birth_month = models.PositiveSmallIntegerField(
        "miesiąc urodzin",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    hired_on = models.DateField("data zatrudnienia", null=True, blank=True)
    is_active = models.BooleanField("aktywny", default=True)

    class Meta:
        verbose_name = "pracownik"
        verbose_name_plural = "pracownicy"
        ordering = ["last_name", "first_name"]
        constraints = [
            models.UniqueConstraint(fields=["company", "external_id"], name="unique_employee_external_id"),
            models.CheckConstraint(
                condition=(
                    models.Q(birth_day__isnull=True, birth_month__isnull=True)
                    | models.Q(
                        birth_day__gte=1,
                        birth_day__lte=31,
                        birth_month__gte=1,
                        birth_month__lte=12,
                    )
                ),
                name="employee_birthday_complete_and_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["company", "birth_month", "birth_day"]),
            models.Index(fields=["company", "last_name"]),
        ]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def birthday_display(self) -> str:
        if self.birth_day and self.birth_month:
            return f"{self.birth_day:02d}.{self.birth_month:02d}"
        return ""

    def clean(self):
        if (self.birth_day is None) != (self.birth_month is None):
            raise ValidationError("Podaj dzień i miesiąc urodzin albo zostaw oba puste.")
        # 29 February is valid (2024 is a leap year); anything else must exist.
        if self.birth_month and self.birth_day > calendar.monthrange(2024, self.birth_month)[1]:
            raise ValidationError({"birth_day": "Taki dzień nie istnieje w tym miesiącu."})
        if self.hired_on and self.hired_on > timezone.localdate():
            raise ValidationError({"hired_on": "Data zatrudnienia nie może być w przyszłości."})

    def years_of_service(self, on: datetime.date) -> int | None:
        if not self.hired_on:
            return None
        years = on.year - self.hired_on.year
        if (on.month, on.day) < (self.hired_on.month, self.hired_on.day):
            years -= 1
        return max(years, 0)
