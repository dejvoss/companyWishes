"""GDPR retention, per data type (see docs/architektura.md, "Retencja danych")."""

import datetime
import logging

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def apply_retention() -> dict[str, int]:
    from apps.cards.models import OpenEvent, Recipient
    from apps.cards.services import anonymize_recipients
    from apps.gifts.services import anonymize_delivered_addresses
    from apps.notifications.models import Message

    now = timezone.now()
    result = {
        # Personalisation lives as long as the link; afterwards a generic card.
        "recipients": anonymize_recipients(
            Recipient.objects.filter(expires_at__lt=now, anonymized_at__isnull=True)
        ),
        "addresses": anonymize_delivered_addresses(),
        "open_events": OpenEvent.objects.filter(
            created_at__lt=now - datetime.timedelta(days=settings.RETENTION_OPEN_EVENTS_DAYS)
        ).delete()[0],
        "messages": Message.objects.filter(
            status__in=[Message.Status.SENT, Message.Status.FAILED],
            updated_at__lt=now - datetime.timedelta(days=settings.RETENTION_MESSAGE_DAYS),
        ).delete()[0],
    }
    logger.info("retention applied: %s", result)
    return result
