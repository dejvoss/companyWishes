from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    FormView,
    ListView,
    TemplateView,
    UpdateView,
)

from apps.api.presenters import SAMPLE_PERSONALIZATION
from apps.cards import services as cards
from apps.cards.contrast import brand_contrast_warnings
from apps.cards.models import LIVE_STATUSES, Campaign, Recipient, Signature
from apps.core.utils import csv_response
from apps.people import services as people
from apps.people.models import Employee

from .forms import (
    AddRecipientsForm,
    CampaignForm,
    CompanySettingsForm,
    EmployeeForm,
    EmployeeImportForm,
    ThrottledAuthenticationForm,
)
from .middleware import SESSION_KEY
from .mixins import HtmxTemplateMixin, PanelMixin

# --- Auth -----------------------------------------------------------------------


@method_decorator([sensitive_post_parameters("password"), never_cache], name="dispatch")
class LoginView(auth_views.LoginView):
    template_name = "panel/auth/login.html"
    authentication_form = ThrottledAuthenticationForm
    redirect_authenticated_user = True


class SwitchCompanyView(PanelMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        company_id = request.POST.get("company_id", "")
        if request.user.memberships.filter(company_id=company_id, company__is_active=True).exists():
            request.session[SESSION_KEY] = int(company_id)
        return redirect("panel:dashboard")


# --- Dashboard ------------------------------------------------------------------


class DashboardView(PanelMixin, TemplateView):
    template_name = "panel/dashboard.html"

    def get_context_data(self, **kwargs):
        today = timezone.localdate()
        recipients = Recipient.objects.for_company(self.company)
        issued = recipients.filter(token_hash__isnull=False)
        issued_count = issued.count()
        opened_count = issued.filter(first_opened_at__isnull=False).count()
        return super().get_context_data(
            employees_count=Employee.objects.for_company(self.company).filter(is_active=True).count(),
            live_campaigns=Campaign.objects.for_company(self.company)
            .filter(status__in=LIVE_STATUSES)
            .exclude(status=Campaign.Status.ARCHIVED)
            .count(),
            cards_sent=issued_count,
            open_rate=round(100 * opened_count / issued_count) if issued_count else 0,
            upcoming_birthdays=people.upcoming_birthdays(self.company, start=today, days=30)[:8],
            recent_campaigns=Campaign.objects.for_company(self.company)
            .annotate(recipient_count=Count("recipients"))
            .order_by("-created_at")[:5],
            today=today,
            **kwargs,
        )


# --- Employees ------------------------------------------------------------------


class EmployeeListView(PanelMixin, HtmxTemplateMixin, ListView):
    tenant_model = Employee
    template_name = "panel/employees/list.html"
    partial_template_name = "panel/employees/_table.html"
    paginate_by = 25

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
                | Q(position__icontains=q)
                | Q(department__icontains=q)
            )
        status = self.request.GET.get("status", "active")
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            q=self.request.GET.get("q", ""),
            status=self.request.GET.get("status", "active"),
            **kwargs,
        )


class EmployeeFormMixin(PanelMixin):
    tenant_model = Employee
    form_class = EmployeeForm
    template_name = "panel/employees/form.html"
    require_edit = True
    success_url = reverse_lazy("panel:employees")

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "company": self.company}


class EmployeeCreateView(EmployeeFormMixin, CreateView):
    def form_valid(self, form):
        messages.success(self.request, f"Dodano: {form.instance.full_name}.")
        return super().form_valid(form)


class EmployeeUpdateView(EmployeeFormMixin, UpdateView):
    def form_valid(self, form):
        messages.success(self.request, "Zapisano zmiany.")
        return super().form_valid(form)


class EmployeeDeleteView(PanelMixin, DeleteView):
    tenant_model = Employee
    template_name = "panel/employees/confirm_delete.html"
    require_edit = True
    success_url = reverse_lazy("panel:employees")

    def form_valid(self, form):
        employee = self.get_object()
        people.delete_employee(employee)
        messages.success(self.request, "Usunięto dane pracownika (także z wysłanych kartek).")
        return HttpResponseRedirect(self.success_url)


class EmployeeImportView(PanelMixin, FormView):
    form_class = EmployeeImportForm
    template_name = "panel/employees/import.html"
    require_edit = True

    def form_valid(self, form):
        try:
            result = people.import_employees_csv(
                self.company,
                form.cleaned_data["file"],
                deactivate_missing=form.cleaned_data["deactivate_missing"],
            )
        except people.CsvImportError as exc:
            form.add_error("file", str(exc))
            return self.form_invalid(form)
        if not result.ok:
            return self.render_to_response(self.get_context_data(form=form, errors=result.errors))
        messages.success(
            self.request,
            f"Import zakończony: {result.created} nowych, {result.updated} zaktualizowanych"
            + (f", {result.deactivated} dezaktywowanych." if result.deactivated else "."),
        )
        return redirect("panel:employees")


class EmployeeImportTemplateView(PanelMixin, View):
    def get(self, request):
        return csv_response(
            "szablon-pracownicy.csv",
            people.TEMPLATE_HEADER,
            [
                [
                    "anna.nowak@firma.pl",
                    "Anna",
                    "Nowak",
                    "anna.nowak@firma.pl",
                    "Specjalistka ds. marketingu",
                    "Marketing",
                    "24.06",
                    "2019-03-01",
                ]
            ],
        )


class EmployeeExportView(PanelMixin, View):
    def get(self, request):
        rows = (
            [
                e.external_id,
                e.first_name,
                e.last_name,
                e.email,
                e.position,
                e.department,
                e.birthday_display,
                e.hired_on.isoformat() if e.hired_on else "",
            ]
            for e in Employee.objects.for_company(self.company).filter(is_active=True).iterator()
        )
        return csv_response("pracownicy.csv", people.TEMPLATE_HEADER, rows)


# --- Campaigns ------------------------------------------------------------------


class CampaignListView(PanelMixin, ListView):
    tenant_model = Campaign
    template_name = "panel/campaigns/list.html"
    paginate_by = 20

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("template_version__template", "price_tier")
            .annotate(
                recipient_count=Count("recipients"),
                opened_count=Count("recipients", filter=Q(recipients__first_opened_at__isnull=False)),
            )
            .order_by("-created_at")  # Meta.ordering is ignored in GROUP BY queries
        )


class CampaignFormMixin(PanelMixin):
    tenant_model = Campaign
    form_class = CampaignForm
    template_name = "panel/campaigns/form.html"
    require_edit = True

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "company": self.company}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context["form"]
        context["preview_headline"] = cards.render_text(
            form["headline"].value() or "", SAMPLE_PERSONALIZATION
        )
        context["preview_message"] = cards.render_text(form["message"].value() or "", SAMPLE_PERSONALIZATION)
        context["template_gallery"] = gallery = form.template_gallery()
        context["gallery_occasions"] = form.gallery_occasions(gallery)
        return context

    def get_success_url(self):
        return reverse("panel:campaign", args=[self.object.pk])


class CampaignCreateView(CampaignFormMixin, CreateView):
    def get_initial(self):
        return {
            "headline": "Wszystkiego najlepszego, {first_name}!",
            "sender_name": self.company.sender_name,
        }

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Utworzono kampanię. Dodaj odbiorców, a potem wyślij do opłacenia.")
        return super().form_valid(form)


class CampaignUpdateView(CampaignFormMixin, UpdateView):
    def get_object(self, queryset=None):
        campaign = super().get_object(queryset)
        cards.ensure_editable(campaign)
        return campaign

    def form_valid(self, form):
        messages.success(self.request, "Zapisano zmiany.")
        return super().form_valid(form)


class CampaignDetailView(PanelMixin, HtmxTemplateMixin, DetailView):
    tenant_model = Campaign
    template_name = "panel/campaigns/detail.html"
    partial_template_name = "panel/campaigns/_recipients.html"

    def get_queryset(self):
        return super().get_queryset().select_related("template_version__template", "price_tier")

    def get_context_data(self, **kwargs):
        campaign = self.object
        recipients = (
            campaign.recipients.select_related("selection")
            .annotate(signature_count=Count("signatures", filter=Q(signatures__is_hidden=False)))
            .order_by("-created_at")
        )
        page = Paginator(recipients, 25).get_page(self.request.GET.get("page"))
        hr_targets = cards.HR_TRANSITIONS.get(campaign.status, set())
        return super().get_context_data(
            stats=cards.campaign_stats(campaign),
            recipients_page=page,
            transitions=campaign.transitions.select_related("actor"),
            hr_actions=[
                (s, HR_ACTION_LABELS[s]) for s in cards.allowed_transitions(campaign) if s in hr_targets
            ],
            blocked_reason=_submit_blocked_reason(campaign),
            steps=campaign_steps(campaign),
            card_preview_url=cards.preview_url(campaign),
            contrast_warnings=brand_contrast_warnings(self.company, campaign.template_version),
            next_step=NEXT_STEP_HINTS.get(campaign.status, ""),
            preview_headline=cards.render_text(campaign.headline, SAMPLE_PERSONALIZATION),
            preview_message=cards.render_text(campaign.message, SAMPLE_PERSONALIZATION),
            **kwargs,
        )


Status = Campaign.Status

HR_ACTION_LABELS = {
    Status.AWAITING_PAYMENT: (
        "Wyślij do rozliczenia",
        "btn--primary",
        "Po wysłaniu kampanii nie można edytować. Kontynuować?",
    ),
    Status.DRAFT: ("Wróć do edycji", "btn--secondary", ""),
    Status.ARCHIVED: ("Anuluj kampanię", "btn--ghost", "Na pewno anulować tę kampanię?"),
}

NEXT_STEP_HINTS = {
    Status.DRAFT: "Dodaj odbiorców i sprawdź treść, a następnie wyślij kampanię do rozliczenia.",
    Status.AWAITING_PAYMENT: (
        "Czekamy na przedpłatę. Fakturę otrzymasz e-mailem; linki wygenerujemy po zaksięgowaniu wpłaty."
    ),
    Status.PAID: "Płatność zaksięgowana — wysyłka rozpocznie się wkrótce.",
    Status.SENDING: (
        "Kartki są wysyłane. Możesz pobrać linki (np. do Slacka/Teams) i link do podpisów dla zespołu."
    ),
    Status.SELECTION_OPEN: (
        "Pracownicy wybierają prezenty. Po terminie osoby bez wyboru dostaną prezent domyślny."
    ),
    Status.SELECTION_CLOSED: "Wybór zamknięty — przygotowujemy zamówienia.",
    Status.FULFILLING: "Paczki są w drodze. Statusy przesyłek aktualizują się co godzinę.",
    Status.DELIVERED: "Wszystkie paczki doręczone. 🎉",
}


def campaign_steps(campaign: Campaign) -> list[tuple[str, str]]:
    flow = [Status.DRAFT, Status.AWAITING_PAYMENT, Status.PAID, Status.SENDING]
    if campaign.has_gifts:
        flow += [Status.SELECTION_OPEN, Status.SELECTION_CLOSED, Status.FULFILLING, Status.DELIVERED]
    flow.append(Status.ARCHIVED)
    current = flow.index(campaign.status) if campaign.status in flow else len(flow)
    return [
        (Status(s).label, "is-done" if i < current else "is-current" if i == current else "")
        for i, s in enumerate(flow)
    ]


def _submit_blocked_reason(campaign: Campaign) -> str:
    if campaign.status != Status.DRAFT:
        return ""
    return cards.transition_blocker(campaign, Status.AWAITING_PAYMENT) or ""


class CampaignPreviewView(PanelMixin, View):
    """htmx: live preview of placeholders while typing the campaign text."""

    def post(self, request):
        html = render_to_string(
            "panel/campaigns/_preview.html",
            {
                "preview_headline": cards.render_text(
                    request.POST.get("headline", "")[:200], SAMPLE_PERSONALIZATION
                ),
                "preview_message": cards.render_text(
                    request.POST.get("message", "")[:2000], SAMPLE_PERSONALIZATION
                ),
            },
        )
        return HttpResponse(html)


class CampaignAddRecipientsView(PanelMixin, FormView):
    form_class = AddRecipientsForm
    template_name = "panel/campaigns/add_recipients.html"
    require_edit = True

    def get_campaign(self):
        campaign = self.get_tenant_object(Campaign, pk=self.kwargs["pk"])
        cards.ensure_editable(campaign)
        return campaign

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "company": self.company}

    def get_context_data(self, **kwargs):
        return super().get_context_data(campaign=self.get_campaign(), **kwargs)

    def form_valid(self, form):
        campaign = self.get_campaign()
        try:
            added = cards.add_recipients(campaign, form.selected_employees())
        except ValidationError as exc:
            messages.error(self.request, " ".join(exc.messages))
        else:
            messages.success(self.request, f"Dodano odbiorców: {added}.")
        return redirect("panel:campaign", pk=campaign.pk)


class CampaignRemoveRecipientView(PanelMixin, View):
    require_edit = True
    http_method_names = ["post"]

    def post(self, request, pk, recipient_pk):
        campaign = self.get_tenant_object(Campaign, pk=pk)
        recipient = self.get_tenant_object(Recipient, pk=recipient_pk, campaign=campaign)
        cards.remove_recipient(campaign, recipient)
        if request.htmx:
            return HttpResponse("")
        messages.success(request, "Usunięto odbiorcę.")
        return redirect("panel:campaign", pk=pk)


class CampaignTransitionView(PanelMixin, View):
    """HR-side state changes only (submit for payment, back to draft, cancel)."""

    require_edit = True
    http_method_names = ["post"]

    def post(self, request, pk):
        campaign = self.get_tenant_object(Campaign, pk=pk)
        target = request.POST.get("target", "")
        try:
            cards.transition(campaign, target, actor=request.user, hr_only=True)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, TRANSITION_MESSAGES.get(target, "Zmieniono status kampanii."))
        return redirect("panel:campaign", pk=pk)


TRANSITION_MESSAGES = {
    Campaign.Status.AWAITING_PAYMENT: (
        "Wysłano do rozliczenia. Linki zostaną wygenerowane po zaksięgowaniu przedpłaty."
    ),
    Campaign.Status.DRAFT: "Kampania wróciła do edycji.",
    Campaign.Status.ARCHIVED: "Kampania została anulowana.",
}


class CampaignLinksExportView(PanelMixin, View):
    """CSV of personal links, e.g. to send them via Slack/Teams. Only once live."""

    require_edit = True

    def get(self, request, pk):
        campaign = self.get_tenant_object(Campaign, pk=pk)
        if not campaign.is_live:
            raise PermissionDenied("Linki są dostępne po opłaceniu i rozpoczęciu wysyłki.")
        rows = (
            [r.display_name, r.email, cards.card_url(r), cards.sign_url(r)]
            for r in campaign.recipients.filter(token_hash__isnull=False, anonymized_at__isnull=True)
            .select_related("company")
            .iterator()
        )
        response = csv_response(
            f"linki-{campaign.pk}.csv",
            ["odbiorca", "email", "link_do_kartki", "link_do_podpisow"],
            rows,
        )
        response["Cache-Control"] = "no-store"
        return response


class RecipientSignaturesView(PanelMixin, DetailView):
    tenant_model = Recipient
    template_name = "panel/campaigns/signatures.html"
    context_object_name = "recipient"

    def get_queryset(self):
        return (
            super().get_queryset().filter(campaign_id=self.kwargs["campaign_pk"]).select_related("campaign")
        )

    def get_context_data(self, **kwargs):
        recipient = self.object
        return super().get_context_data(
            signatures=recipient.signatures.all(),
            sign_url=cards.sign_url(recipient) if recipient.is_issued else None,
            **kwargs,
        )


class SignatureToggleView(PanelMixin, View):
    require_edit = True
    http_method_names = ["post"]

    def post(self, request, pk):
        signature = self.get_tenant_object(Signature, pk=pk)
        cards.set_signature_hidden(signature, not signature.is_hidden)
        if request.htmx:
            return render(request, "panel/campaigns/_signature.html", {"signature": signature})
        return redirect(
            "panel:recipient_signatures",
            campaign_pk=signature.recipient.campaign_id,
            pk=signature.recipient_id,
        )


# --- Company settings -------------------------------------------------------------


class CompanySettingsView(PanelMixin, UpdateView):
    form_class = CompanySettingsForm
    template_name = "panel/settings.html"
    require_owner = True
    success_url = reverse_lazy("panel:settings")

    def get_object(self, queryset=None):
        return self.company

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            domains=self.company.domains.order_by("-is_primary", "host"),
            members=self.company.memberships.select_related("user").order_by("user__email"),
            **kwargs,
        )

    def form_valid(self, form):
        messages.success(self.request, "Zapisano ustawienia firmy.")
        return super().form_valid(form)
