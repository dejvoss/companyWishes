from django.contrib import admin, messages

from . import services
from .models import PriceTier, Product, Selection, Supplier


@admin.register(PriceTier)
class PriceTierAdmin(admin.ModelAdmin):
    list_display = ["name", "price", "is_active"]
    list_filter = ["is_active"]


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "is_active"]
    search_fields = ["name", "code"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Editing a product creates a new version; history is never overwritten."""

    fields = ["tier", "supplier", "name", "description", "sku", "purchase_price", "image", "is_default"]
    list_display = ["name", "tier", "supplier", "purchase_price", "version", "is_default", "is_archived"]
    list_filter = ["is_archived", "tier", "supplier"]
    search_fields = ["name", "sku"]
    readonly_fields = ["family", "version", "is_archived"]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("tier", "supplier")

    def save_model(self, request, obj, form, change):
        if not change:
            return super().save_model(request, obj, form, change)
        if obj.is_archived:
            messages.error(request, "Zarchiwizowanej wersji nie można edytować.")
            return
        changes = {name: form.cleaned_data[name] for name in form.changed_data}
        new = services.new_product_version(Product.objects.get(pk=obj.pk), **changes)
        obj.pk = new.pk
        messages.info(request, f"Utworzono wersję v{new.version}; poprzednia została zarchiwizowana.")


@admin.register(Selection)
class SelectionAdmin(admin.ModelAdmin):
    list_display = ["recipient", "product_name", "is_default", "city", "company"]
    list_filter = ["is_default", "company"]
    search_fields = ["product_name", "full_name"]
    readonly_fields = [f.name for f in Selection._meta.fields]

    def has_add_permission(self, request):
        return False
