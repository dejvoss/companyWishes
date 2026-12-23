from django import forms
from django.contrib import admin, messages
from django.shortcuts import render

from apps.gifts.models import Product

from . import services
from .models import Order, Shipment


class ShipmentInline(admin.TabularInline):
    model = Shipment
    extra = 0


class ReplaceProductForm(forms.Form):
    product = forms.ModelChoiceField(label="Produkt równoważny", queryset=Product.objects.none())

    def __init__(self, *args, tier, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(tier=tier, is_archived=False)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """The manual queue: filter status = "Błąd — wymaga akcji"."""

    list_display = ["__str__", "company", "campaign", "status", "attempts", "remote_id", "updated_at"]
    list_filter = ["status", "supplier_name"]
    search_fields = ["remote_id", "product_name", "company__name"]
    readonly_fields = [f.name for f in Order._meta.fields]
    inlines = [ShipmentInline]
    actions = ["retry", "replace_product"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Ponów (po sprawdzeniu w BaseLinkerze, że zamówienia tam nie ma)")
    def retry(self, request, queryset):
        for order in queryset.filter(status=Order.Status.FAILED):
            services.retry_order(order)
        self.message_user(request, "Ponowiono zaznaczone zamówienia z błędem.")

    @admin.action(description="Podmień na produkt równoważny")
    def replace_product(self, request, queryset):
        failed = queryset.filter(status=Order.Status.FAILED).select_related("selection__product")
        if not failed:
            self.message_user(request, "Podmiana dotyczy tylko zamówień z błędem.", messages.WARNING)
            return None
        tier = failed[0].selection.product.tier
        form = ReplaceProductForm(request.POST if "apply" in request.POST else None, tier=tier)
        if form.is_valid():
            for order in failed:
                try:
                    services.replace_product(order, form.cleaned_data["product"])
                except ValueError as exc:
                    self.message_user(request, f"{order}: {exc}", messages.ERROR)
            return None
        return render(
            request,
            "admin/action_form.html",
            {
                **self.admin_site.each_context(request),
                "title": "Podmień produkt",
                "form": form,
                "objects": failed,
                "action": "replace_product",
                "opts": self.model._meta,
            },
        )
