from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import render

from . import services
from .models import Campaign, CampaignTransition, Recipient, Signature, Template, TemplateVersion

Status = Campaign.Status


class TemplateVersionInline(admin.TabularInline):
    """Versions come from the cards build via `manage.py sync_templates`."""

    model = TemplateVersion
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    fields = ["version", "is_published", "manifest"]

    def get_readonly_fields(self, request, obj=None):
        return ["version", "is_published", "manifest"]


@admin.register(Template)
class TemplateAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "occasion", "company", "is_active"]
    list_filter = ["occasion", "is_active"]
    search_fields = ["name", "code"]
    prepopulated_fields = {"code": ["name"]}
    inlines = [TemplateVersionInline]


@admin.register(TemplateVersion)
class TemplateVersionAdmin(admin.ModelAdmin):
    list_display = ["__str__", "is_published", "created_at"]
    list_filter = ["is_published", "template"]

    def get_readonly_fields(self, request, obj=None):
        # Published versions are immutable — sent cards must never change.
        return ["template", "version", "manifest", "is_published"] if obj and obj.is_published else []


class TransitionInline(admin.TabularInline):
    model = CampaignTransition
    extra = 0
    can_delete = False
    readonly_fields = ["from_status", "to_status", "actor", "note", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False


class OverrideForm(forms.Form):
    reason = forms.CharField(
        label="Powód (zapisany w historii)",
        max_length=300,
        help_text="Np. „abonament roczny — faktura zbiorcza FV/2026/11”.",
    )


def _transition_action(target: str, description: str):
    def action(modeladmin, request, queryset):
        done = 0
        for campaign in queryset:
            try:
                services.transition(campaign, target, actor=request.user, note="backoffice")
                done += 1
            except ValidationError as exc:
                modeladmin.message_user(request, f"{campaign}: {' '.join(exc.messages)}", messages.ERROR)
        if done:
            modeladmin.message_user(request, f"Zmieniono status: {done}.", messages.SUCCESS)

    action.__name__ = f"to_{target}"
    return admin.action(description=description)(action)


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "occasion", "status", "is_recurring", "created_at"]
    list_filter = ["status", "occasion", "is_recurring"]
    search_fields = ["name", "company__name"]
    autocomplete_fields = ["company"]
    readonly_fields = ["status", "sent_at", "created_by"]
    inlines = [TransitionInline]
    actions = [
        "mark_paid_override",
        "create_invoice",
        _transition_action(Status.SENDING, "Rozpocznij wysyłkę (generuje linki)"),
        _transition_action(Status.SELECTION_OPEN, "Otwórz wybór prezentów"),
        _transition_action(Status.SELECTION_CLOSED, "Zamknij wybór (przydziela domyślne)"),
        _transition_action(Status.FULFILLING, "Utwórz zamówienia u hurtowni"),
        _transition_action(Status.ARCHIVED, "Archiwizuj"),
    ]

    @admin.action(description="Oznacz jako opłaconą (bez wpłaty — z powodem)")
    def mark_paid_override(self, request, queryset):
        form = OverrideForm(request.POST if "apply" in request.POST else None)
        if form.is_valid():
            for campaign in queryset:
                try:
                    services.transition(
                        campaign,
                        Status.PAID,
                        actor=request.user,
                        override_reason=form.cleaned_data["reason"],
                    )
                except ValidationError as exc:
                    self.message_user(request, f"{campaign}: {' '.join(exc.messages)}", messages.ERROR)
            return None
        return render(
            request,
            "admin/action_form.html",
            {
                **self.admin_site.each_context(request),
                "title": "Oznacz jako opłacone",
                "form": form,
                "objects": queryset,
                "action": "mark_paid_override",
                "opts": self.model._meta,
            },
        )

    @admin.action(description="Wystaw fakturę zaliczkową")
    def create_invoice(self, request, queryset):
        from apps.billing.services import create_prepayment_invoice

        for campaign in queryset:
            try:
                create_prepayment_invoice(campaign)
            except ValueError as exc:
                self.message_user(request, f"{campaign}: {exc}", messages.ERROR)


@admin.register(Recipient)
class RecipientAdmin(admin.ModelAdmin):
    list_display = ["__str__", "campaign", "open_count", "first_opened_at", "expires_at"]
    list_filter = ["occasion"]
    search_fields = ["personalization__full_name", "email", "public_id"]
    exclude = ["token_hash", "sign_token_hash"]
    readonly_fields = [
        f.name for f in Recipient._meta.fields if f.name not in ("token_hash", "sign_token_hash")
    ]

    def has_add_permission(self, request):
        return False


@admin.register(Signature)
class SignatureAdmin(admin.ModelAdmin):
    list_display = ["author_name", "recipient", "is_hidden", "created_at"]
    list_filter = ["is_hidden"]
    list_editable = ["is_hidden"]
