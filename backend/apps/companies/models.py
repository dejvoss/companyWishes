import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TimeStampedModel

from .validators import FileSizeValidator, hex_color_validator, validate_subdomain


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("E-mail jest wymagany")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True)
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """HR panel / backoffice user. Logs in with e-mail; no username."""

    username = None
    email = models.EmailField("e-mail", unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "użytkownik"
        verbose_name_plural = "użytkownicy"

    def __str__(self):
        return self.get_full_name() or self.email


def logo_upload_to(instance, filename):
    # Never trust the client's filename.
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"logos/{uuid.uuid4().hex}.{ext}"


class Company(TimeStampedModel):
    name = models.CharField("nazwa", max_length=200)
    slug = models.CharField("subdomena", max_length=40, unique=True, validators=[validate_subdomain])
    tax_id = models.CharField("NIP", max_length=20, blank=True)
    billing_email = models.EmailField("e-mail do faktur", blank=True)
    primary_color = models.CharField(
        "kolor główny", max_length=7, default="#1f3a5f", validators=[hex_color_validator]
    )
    accent_color = models.CharField(
        "kolor akcentu", max_length=7, default="#e8a33d", validators=[hex_color_validator]
    )
    logo = models.ImageField(
        "logo",
        upload_to=logo_upload_to,
        blank=True,
        validators=[
            FileExtensionValidator(["png", "jpg", "jpeg", "webp"]),
            FileSizeValidator(settings.LOGO_MAX_BYTES),
        ],
        help_text="PNG, JPG lub WEBP, maks. 1 MB. SVG nie jest akceptowane ze względów bezpieczeństwa.",
    )
    sender_name = models.CharField("podpis nadawcy", max_length=120, blank=True, help_text="Np. „Zespół HR”.")
    # Office address: default gifts for people who did not choose go here.
    office_street = models.CharField("ulica i numer (biuro)", max_length=200, blank=True)
    office_postal_code = models.CharField("kod pocztowy (biuro)", max_length=6, blank=True)
    office_city = models.CharField("miejscowość (biuro)", max_length=100, blank=True)
    is_active = models.BooleanField("aktywna", default=True)

    class Meta:
        verbose_name = "firma"
        verbose_name_plural = "firmy"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def primary_domain(self):
        return self.domains.filter(is_primary=True).first()


class Domain(TimeStampedModel):
    """Maps a host to a tenant. Subdomains, aliases and custom domains alike."""

    host = models.CharField("host", max_length=253, unique=True)
    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, related_name="domains", verbose_name="firma"
    )
    is_primary = models.BooleanField(
        "główna", default=False, help_text="Aliasy przekierowują (301) na domenę główną."
    )

    class Meta:
        verbose_name = "domena"
        verbose_name_plural = "domeny"
        constraints = [
            models.UniqueConstraint(
                fields=["company"],
                condition=models.Q(is_primary=True),
                name="one_primary_domain_per_company",
            ),
            models.UniqueConstraint(Lower("host"), name="domain_host_ci_unique"),
        ]

    def __str__(self):
        return self.host

    def save(self, *args, **kwargs):
        self.host = self.host.strip().lower().rstrip(".")
        super().save(*args, **kwargs)


class Membership(TimeStampedModel):
    class Role(models.TextChoices):
        OWNER = "owner", "Właściciel"
        MANAGER = "manager", "Menedżer"
        VIEWER = "viewer", "Podgląd"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField("rola", max_length=16, choices=Role.choices, default=Role.VIEWER)

    class Meta:
        verbose_name = "członkostwo"
        verbose_name_plural = "członkostwa"
        constraints = [
            models.UniqueConstraint(fields=["user", "company"], name="unique_membership"),
        ]

    def __str__(self):
        return f"{self.user} @ {self.company} ({self.get_role_display()})"

    @property
    def can_edit(self) -> bool:
        return self.role in (self.Role.OWNER, self.Role.MANAGER)

    @property
    def can_manage_company(self) -> bool:
        return self.role == self.Role.OWNER
