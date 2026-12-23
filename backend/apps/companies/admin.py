from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Company, Domain, Membership, User


class DomainInline(admin.TabularInline):
    model = Domain
    extra = 0


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug", "tax_id"]
    readonly_fields = ["slug"]
    inlines = [DomainInline, MembershipInline]
    fieldsets = [
        (None, {"fields": ["name", "slug", "is_active"]}),
        ("Branding", {"fields": ["primary_color", "accent_color", "logo", "sender_name"]}),
        ("Faktury", {"fields": ["tax_id", "billing_email"]}),
        ("Adres biura", {"fields": ["office_street", "office_postal_code", "office_city"]}),
    ]

    def get_readonly_fields(self, request, obj=None):
        # Subdomain changes go through companies.services.change_subdomain (keeps aliases).
        return ["slug"] if obj else []

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            from .services import ensure_primary_domain

            ensure_primary_domain(obj)


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ["host", "company", "is_primary"]
    list_filter = ["is_primary"]
    search_fields = ["host", "company__name"]
    autocomplete_fields = ["company"]


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "is_staff", "is_active"]
    search_fields = ["email", "first_name", "last_name"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Dane", {"fields": ["first_name", "last_name"]}),
        ("Uprawnienia", {"fields": ["is_active", "is_staff", "is_superuser", "groups", "user_permissions"]}),
        ("Daty", {"fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [(None, {"classes": ["wide"], "fields": ["email", "password1", "password2"]})]
    inlines = [MembershipInline]
