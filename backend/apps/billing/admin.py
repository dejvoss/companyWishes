from django import forms
from django.contrib import admin, messages
from django.shortcuts import render
from django.utils import timezone

from . import services
from .models import Invoice, Payment


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ["amount", "received_at", "reference", "created_at"]
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False  # use the "register payment" action (it drives the campaign state)


class RegisterPaymentForm(forms.Form):
    amount = forms.DecimalField(label="Kwota brutto", max_digits=12, decimal_places=2, min_value=0.01)
    received_at = forms.DateField(label="Data wpływu", initial=timezone.localdate)
    reference = forms.CharField(label="Tytuł przelewu", required=False)


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["__str__", "company", "campaign", "status", "total_gross_display", "paid_display"]
    list_filter = ["status"]
    search_fields = ["number", "company__name", "campaign__name"]
    readonly_fields = ["status", "number", "remote_id", "ksef_number", "issued_at", "last_error"]
    inlines = [PaymentInline]
    actions = ["register_payment", "retry_issue"]

    @admin.display(description="Brutto")
    def total_gross_display(self, obj):
        return f"{obj.total_gross} zł"

    @admin.display(description="Wpłacono")
    def paid_display(self, obj):
        return f"{obj.paid_amount} zł"

    @admin.action(description="Zarejestruj wpłatę")
    def register_payment(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "Wybierz dokładnie jedną fakturę.", messages.WARNING)
            return None
        invoice = queryset.get()
        form = RegisterPaymentForm(
            request.POST if "apply" in request.POST else None,
            initial={"amount": invoice.total_gross - invoice.paid_amount},
        )
        if form.is_valid():
            services.register_payment(invoice, actor=request.user, **form.cleaned_data)
            self.message_user(request, "Zarejestrowano wpłatę.", messages.SUCCESS)
            return None
        return render(
            request,
            "admin/action_form.html",
            {
                **self.admin_site.each_context(request),
                "title": f"Wpłata do: {invoice}",
                "form": form,
                "objects": [invoice],
                "action": "register_payment",
                "opts": self.model._meta,
            },
        )

    @admin.action(description="Ponów wystawienie (błąd → szkic)")
    def retry_issue(self, request, queryset):
        from .tasks import issue_invoice

        ids = list(queryset.filter(status=Invoice.Status.FAILED).values_list("pk", flat=True))
        Invoice.objects.filter(pk__in=ids).update(status=Invoice.Status.DRAFT)
        for pk in ids:
            issue_invoice.delay(pk)
        self.message_user(
            request, f"Ponowiono: {len(ids)}. Sprawdź wcześniej w Fakturowni, czy faktura nie powstała."
        )
