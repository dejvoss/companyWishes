from django.contrib import admin

from .models import Message
from .tasks import send_message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["kind", "to", "status", "attempts", "created_at", "sent_at"]
    list_filter = ["status", "kind"]
    search_fields = ["to", "idempotency_key"]
    readonly_fields = [f.name for f in Message._meta.fields]
    actions = ["requeue"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Ponów wysyłkę (błędne → oczekujące)")
    def requeue(self, request, queryset):
        ids = list(queryset.filter(status=Message.Status.FAILED).values_list("pk", flat=True))
        Message.objects.filter(pk__in=ids).update(status=Message.Status.PENDING, attempts=0)
        for pk in ids:
            send_message.delay(pk)
        self.message_user(request, f"Ponowiono: {len(ids)}.")
