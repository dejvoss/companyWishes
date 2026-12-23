import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, make_msgid
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import Kind, Message

logger = logging.getLogger(__name__)

__all__ = ["Kind", "queue", "deliver"]


def queue(*, company, kind: str, to: str, context: dict, idempotency_key: str) -> Message:
    """Write an outbox row and send it after the surrounding transaction commits.

    Calling twice with the same key is a no-op, so Celery retries and repeated
    beats never e-mail anyone twice.
    """
    message, created = Message.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={"company": company, "kind": kind, "to": to, "context": context},
    )
    if created:
        from .tasks import send_message

        transaction.on_commit(lambda: send_message.delay(message.pk))
    return message


def _render(message: Message) -> tuple[str, str, str]:
    context = build_context(message)
    base = f"notifications/email/{message.kind}"
    subject = render_to_string(f"{base}_subject.txt", context).strip()
    text = render_to_string(f"{base}.txt", context)
    html = render_to_string(f"{base}.html", context)
    return subject, text, html


def build_context(message: Message) -> dict:
    from apps.cards.models import Recipient
    from apps.cards.services import card_url

    recipient = Recipient.objects.select_related("company", "campaign").get(
        pk=message.context["recipient_id"]
    )
    company = recipient.company
    return {
        "company": company,
        "recipient": recipient,
        "first_name": recipient.personalization.get("first_name", ""),
        "sender": recipient.campaign.sender_name or company.sender_name or company.name,
        "card_url": card_url(recipient),
    }


def deliver(message_id: int) -> None:
    """Send one outbox message. Safe to call repeatedly.

    Raises on a transient failure so the Celery task retries; the failed
    attempt is recorded first (outside the rolled-back block).
    """
    error = None
    with transaction.atomic():
        message = (
            Message.objects.select_for_update(skip_locked=True)
            .filter(pk=message_id, status=Message.Status.PENDING)
            .first()
        )
        if message is None:
            return  # already sent, failed permanently, or being sent elsewhere
        message.attempts += 1
        try:
            subject, text, html = _render(message)
            email = EmailMultiAlternatives(
                subject,
                text,
                settings.DEFAULT_FROM_EMAIL,
                [message.to],
                headers={"Message-ID": make_msgid(idstring=f"msg{message.pk}")},
            )
            email.attach_alternative(html, "text/html")
            email.send()
        except Exception as exc:
            error = exc
            message.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            if message.attempts >= settings.MESSAGE_MAX_ATTEMPTS:
                message.status = Message.Status.FAILED
                logger.error("message %s failed permanently", message.pk)
        else:
            message.status = Message.Status.SENT
            message.sent_at = timezone.now()
            message.last_error = ""
        message.save(update_fields=["attempts", "status", "sent_at", "last_error", "updated_at"])
    if error is not None and message.status == Message.Status.PENDING:
        raise error
