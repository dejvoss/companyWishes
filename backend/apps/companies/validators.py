import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.deconstruct import deconstructible

SLUG_RE = re.compile(r"^[a-z0-9-]{3,40}$")

hex_color_validator = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Podaj kolor w formacie #RRGGBB.")


def validate_subdomain(value: str) -> None:
    if not SLUG_RE.fullmatch(value) or value.startswith("-") or value.endswith("-"):
        raise ValidationError(
            "Dozwolone: małe litery, cyfry i myślniki (3–40 znaków), bez myślnika na początku i końcu."
        )
    if value in settings.RESERVED_SUBDOMAINS:
        raise ValidationError("Ta nazwa jest zarezerwowana.")


@deconstructible
class FileSizeValidator:
    def __init__(self, max_bytes: int):
        self.max_bytes = max_bytes

    def __call__(self, file):
        if file.size > self.max_bytes:
            raise ValidationError(f"Plik może mieć maksymalnie {self.max_bytes // 1024} KB.")

    def __eq__(self, other):
        return isinstance(other, FileSizeValidator) and other.max_bytes == self.max_bytes
