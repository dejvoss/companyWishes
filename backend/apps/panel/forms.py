import hashlib

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db.models import Q

from apps.cards.models import Campaign, Occasion, Template
from apps.companies.models import Company
from apps.core.utils import get_client_ip
from apps.gifts.models import PriceTier
from apps.people.models import Employee
from apps.people.services import parse_birthday


class ThrottledAuthenticationForm(AuthenticationForm):
    """Login with a per-(IP, e-mail) failure counter against brute force."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Nieprawidłowy e-mail lub hasło.",
        "locked": "Zbyt wiele nieudanych prób. Spróbuj ponownie za kilkanaście minut.",
    }

    def _key(self) -> str:
        email = (self.data.get("username") or "").strip().lower()
        ident = f"{get_client_ip(self.request)}|{email}"
        return "login-fail:" + hashlib.sha256(ident.encode()).hexdigest()

    def clean(self):
        key = self._key()
        if cache.get(key, 0) >= settings.LOGIN_MAX_ATTEMPTS:
            raise ValidationError(self.error_messages["locked"], code="locked")
        try:
            cleaned = super().clean()
        except ValidationError:
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, settings.LOGIN_LOCKOUT_SECONDS)
            raise
        cache.delete(key)
        return cleaned


class EmployeeForm(forms.ModelForm):
    birthday = forms.CharField(
        label="Urodziny (dzień i miesiąc)",
        required=False,
        max_length=10,
        help_text="Format DD.MM — rok nie jest zapisywany.",
        widget=forms.TextInput(attrs={"placeholder": "np. 24.06", "inputmode": "numeric"}),
    )

    class Meta:
        model = Employee
        fields = [
            "first_name",
            "last_name",
            "email",
            "external_id",
            "position",
            "department",
            "hired_on",
            "is_active",
        ]
        widgets = {"hired_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}
        help_texts = {"external_id": "Unikalny w firmie — najczęściej e-mail lub ID z systemu HR."}

    def __init__(self, *args, company: Company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.instance.company = company
        if self.instance.birthday_display:
            self.initial["birthday"] = self.instance.birthday_display

    def clean_birthday(self):
        day, month = parse_birthday(self.cleaned_data["birthday"])
        self.instance.birth_day, self.instance.birth_month = day, month
        return self.cleaned_data["birthday"]

    def clean_external_id(self):
        external_id = self.cleaned_data["external_id"].strip()
        clash = Employee.objects.for_company(self.company).filter(external_id=external_id)
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError("Pracownik o tym identyfikatorze już istnieje.")
        return external_id


class EmployeeImportForm(forms.Form):
    file = forms.FileField(
        label="Plik CSV",
        validators=[FileExtensionValidator(["csv", "txt"])],
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )
    deactivate_missing = forms.BooleanField(
        label="Oznacz jako nieaktywne osoby, których nie ma w pliku",
        required=False,
        help_text="Przydatne przy pełnym eksporcie z systemu HR.",
    )


FEATURE_LABELS = {"envelope": "Koperta", "signatures": "Podpisy zespołu", "gift_picker": "Wybór prezentu"}


class CampaignForm(forms.ModelForm):
    template = forms.ModelChoiceField(
        label="Szablon kartki",
        queryset=Template.objects.none(),
        empty_label=None,
        widget=forms.RadioSelect,
        error_messages={"required": "Wybierz szablon kartki."},
    )

    class Meta:
        model = Campaign
        fields = [
            "name",
            "template",
            "headline",
            "message",
            "locale",
            "sender_name",
            "is_recurring",
            "price_tier",
            "selection_deadline",
        ]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 5}),
            "selection_deadline": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, company: Company, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = company
        self.instance.company = company
        self.fields["template"].queryset = (
            Template.objects.filter(Q(company__isnull=True) | Q(company=company), is_active=True)
            .filter(versions__is_published=True)
            .distinct()
            .order_by("occasion", "name")
        )
        self.fields["price_tier"].queryset = PriceTier.objects.filter(is_active=True)
        self.fields["price_tier"].required = False
        self.fields["price_tier"].empty_label = "Bez prezentu — tylko kartka"
        if self.instance.pk:
            self.fields["template"].initial = self.instance.template_version.template

    def template_gallery(self) -> list[dict]:
        """Data for the visual template picker: thumbnail, features, live preview."""
        from apps.cards import services as cards

        selected = str(self["template"].value() or "")
        gallery = []
        for template in self.fields["template"].queryset.prefetch_related("versions"):
            version = template.latest_version
            if version is None:
                continue
            gallery.append(
                {
                    "id": template.pk,
                    "name": template.name,
                    "occasion": template.occasion,
                    "occasion_label": template.get_occasion_display(),
                    "features": [label for key, label in FEATURE_LABELS.items() if version.features.get(key)],
                    "locales": ", ".join(code.upper() for code in version.locales),
                    "thumbnail_url": cards.template_thumbnail_url(version, self.company),
                    "preview_url": cards.template_preview_url(version, self.company),
                    "checked": str(template.pk) == selected,
                }
            )
        return gallery

    def gallery_occasions(self, gallery: list[dict]) -> list[tuple[str, str]]:
        seen = {item["occasion"]: item["occasion_label"] for item in gallery}
        return [(value, label) for value, label in Occasion.choices if value in seen]

    def clean(self):
        cleaned = super().clean()
        template = cleaned.get("template")
        if template:
            version = template.latest_version
            if version is None:
                self.add_error("template", "Ten szablon nie ma opublikowanej wersji.")
            else:
                # The occasion follows the chosen template — one less field, no mismatch.
                self.instance.template_version = version
                self.instance.occasion = template.occasion
        return cleaned


class AddRecipientsForm(forms.Form):
    MODE_ALL, MODE_DEPARTMENT, MODE_SELECTED = "all", "department", "selected"
    mode = forms.ChoiceField(
        label="Kogo dodać?",
        choices=[
            (MODE_ALL, "Wszystkich aktywnych pracowników"),
            (MODE_DEPARTMENT, "Cały dział"),
            (MODE_SELECTED, "Wybrane osoby"),
        ],
        widget=forms.RadioSelect,
        initial=MODE_ALL,
    )
    department = forms.ChoiceField(label="Dział", required=False)
    employees = forms.ModelMultipleChoiceField(
        label="Osoby",
        queryset=Employee.objects.none(),
        required=False,
        widget=forms.SelectMultiple(attrs={"size": 10}),
    )

    def __init__(self, *args, company: Company, **kwargs):
        super().__init__(*args, **kwargs)
        active = Employee.objects.for_company(company).filter(is_active=True)
        self.base_queryset = active
        departments = active.exclude(department="").values_list("department", flat=True).distinct()
        self.fields["department"].choices = [("", "—")] + [(d, d) for d in sorted(departments)]
        self.fields["employees"].queryset = active

    def selected_employees(self):
        mode = self.cleaned_data["mode"]
        if mode == self.MODE_DEPARTMENT:
            return self.base_queryset.filter(department=self.cleaned_data["department"])
        if mode == self.MODE_SELECTED:
            return self.cleaned_data["employees"]
        return self.base_queryset

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("mode") == self.MODE_DEPARTMENT and not cleaned.get("department"):
            self.add_error("department", "Wybierz dział.")
        if cleaned.get("mode") == self.MODE_SELECTED and not cleaned.get("employees"):
            self.add_error("employees", "Wybierz co najmniej jedną osobę.")
        return cleaned


class CompanySettingsForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = [
            "name",
            "sender_name",
            "primary_color",
            "accent_color",
            "logo",
            "tax_id",
            "billing_email",
            "office_street",
            "office_postal_code",
            "office_city",
        ]
        widgets = {
            "primary_color": forms.TextInput(attrs={"type": "color"}),
            "accent_color": forms.TextInput(attrs={"type": "color"}),
        }
