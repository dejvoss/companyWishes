"""
Business logic for cards and campaigns.

Views, the admin, the public API and Celery tasks all call into this module;
none of them change campaign state on their own.
"""

import datetime
import logging
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.core.tokens import hash_token, is_well_formed
from apps.notifications import services as notifications
from apps.people import services as people

from .models import (
    RECURRING_OCCASIONS,
    Campaign,
    CampaignTransition,
    Occasion,
    OpenEvent,
    Recipient,
    Signature,
)

logger = logging.getLogger(__name__)
Status = Campaign.Status

# --- Text personalisation -----------------------------------------------------

PLACEHOLDER_RE = re.compile(r"\{(first_name|years|position|department)\}")


def render_text(template: str, personalization: dict) -> str:
    """Substitute known placeholders only (never str.format on user input)."""

    def replace(match):
        value = personalization.get(match.group(1))
        return "" if value is None else str(value)

    return PLACEHOLDER_RE.sub(replace, template)


def personalization_for(employee, *, years: int | None = None) -> dict:
    """Snapshot of what the card may show. No birth date, never a year of birth."""
    return {
        "first_name": employee.first_name,
        "full_name": employee.full_name,
        "position": employee.position,
        "department": employee.department,
        "years": years,
    }


# --- State machine ------------------------------------------------------------

TRANSITIONS: dict[str, set[str]] = {
    Status.DRAFT: {Status.AWAITING_PAYMENT, Status.ARCHIVED},
    Status.AWAITING_PAYMENT: {Status.PAID, Status.DRAFT, Status.ARCHIVED},
    Status.PAID: {Status.SENDING},
    Status.SENDING: {Status.SELECTION_OPEN, Status.ARCHIVED},
    Status.SELECTION_OPEN: {Status.SELECTION_CLOSED},
    Status.SELECTION_CLOSED: {Status.FULFILLING},
    Status.FULFILLING: {Status.DELIVERED},
    Status.DELIVERED: {Status.ARCHIVED},
    Status.ARCHIVED: set(),
}

# What an HR user may trigger from the panel. Everything else is backoffice.
HR_TRANSITIONS: dict[str, set[str]] = {
    Status.DRAFT: {Status.AWAITING_PAYMENT, Status.ARCHIVED},
    Status.AWAITING_PAYMENT: {Status.DRAFT},
}


class TransitionError(ValidationError):
    pass


def allowed_transitions(campaign: Campaign) -> list[str]:
    return [s for s in TRANSITIONS[campaign.status] if transition_blocker(campaign, s) is None]


def transition_blocker(campaign: Campaign, target: str, *, override_reason: str = "") -> str | None:
    """Return why a transition is not allowed, or None."""
    if target == Status.AWAITING_PAYMENT and not campaign.is_recurring and not campaign.recipients.exists():
        return "Dodaj co najmniej jednego odbiorcę."
    if target == Status.PAID and not override_reason:
        from apps.billing.services import prepayment_satisfied

        if not prepayment_satisfied(campaign):
            return "Brak wymaganej przedpłaty."
    if target == Status.SELECTION_OPEN and not campaign.has_gifts:
        return "Kampania nie zawiera prezentów."
    if target == Status.SELECTION_CLOSED:
        today = timezone.localdate()
        if campaign.selection_deadline and campaign.selection_deadline >= today and not override_reason:
            return "Termin wyboru jeszcze nie minął."
    if target == Status.ARCHIVED and campaign.status == Status.SENDING and campaign.has_gifts:
        return "Kampania z prezentami musi przejść przez realizację zamówień."
    return None


def transition(
    campaign: Campaign,
    target: str,
    *,
    actor=None,
    note: str = "",
    override_reason: str = "",
    hr_only: bool = False,
) -> Campaign:
    """The only way to change `Campaign.status`.

    Validates the edge and its guard, writes the audit log and schedules side
    effects after commit. `override_reason` lets the backoffice skip soft guards
    (e.g. mark as paid under a subscription) — the reason is logged.
    """
    with transaction.atomic():
        locked = Campaign.objects.select_for_update().get(pk=campaign.pk)
        source = locked.status
        allowed = HR_TRANSITIONS if hr_only else TRANSITIONS
        if target not in allowed.get(source, set()):
            raise TransitionError(
                f"Niedozwolona zmiana statusu: {Status(source).label} → {Status(target).label}."
            )
        if error := transition_blocker(locked, target, override_reason=override_reason):
            raise TransitionError(error)

        locked.status = target
        update_fields = ["status", "updated_at"]
        if target == Status.SENDING:
            locked.sent_at = timezone.now()
            update_fields.append("sent_at")
        locked.save(update_fields=update_fields)
        CampaignTransition.objects.create(
            campaign=locked,
            from_status=source,
            to_status=target,
            actor=actor,
            note="; ".join(filter(None, [note, override_reason and f"override: {override_reason}"])),
        )
        _run_entry_actions(locked)
    # Keep the caller's instance in sync so it is never used with a stale status.
    campaign.status, campaign.sent_at = locked.status, locked.sent_at
    logger.info("campaign %s: %s -> %s", campaign.pk, source, target)
    return campaign


def _run_entry_actions(campaign: Campaign) -> None:
    """Side effects of entering a state. Runs inside the transition transaction;
    anything external is deferred with on_commit by the callee."""
    if campaign.status == Status.SENDING:
        issue_links(campaign.recipients.filter(token_hash__isnull=True))
    elif campaign.status == Status.SELECTION_CLOSED:
        from apps.gifts.services import assign_default_selections

        assign_default_selections(campaign)
    elif campaign.status == Status.FULFILLING:
        from apps.fulfillment.services import create_orders

        create_orders(campaign)


# --- Campaign editing ---------------------------------------------------------


def ensure_editable(campaign: Campaign) -> None:
    if not campaign.is_editable:
        raise PermissionDenied("Kampanię można edytować tylko w statusie szkicu.")


@transaction.atomic
def add_recipients(campaign: Campaign, employees) -> int:
    """Add employees to a draft campaign. Idempotent (skips people already added)."""
    ensure_editable(campaign)
    if campaign.is_recurring:
        raise ValidationError("Do kampanii automatycznej odbiorcy dodają się sami.")
    already = set(campaign.recipients.values_list("employee_id", flat=True))
    new = [
        Recipient(
            company=campaign.company,
            campaign=campaign,
            employee=employee,
            personalization=personalization_for(
                employee, years=employee.years_of_service(timezone.localdate())
            ),
            email=employee.email,
            occasion=campaign.occasion,
        )
        for employee in employees
        if employee.pk not in already and employee.company_id == campaign.company_id
    ]
    Recipient.objects.bulk_create(new, batch_size=500)
    return len(new)


@transaction.atomic
def remove_recipient(campaign: Campaign, recipient: Recipient) -> None:
    ensure_editable(campaign)
    if recipient.campaign_id != campaign.pk:
        raise PermissionDenied
    recipient.delete()


# --- Links --------------------------------------------------------------------


def issue_links(recipients) -> int:
    """Activate links: store token hashes, set expiry, queue e-mails.

    Called only once a campaign is paid and sending — no payment, no links.
    """
    expires_at = timezone.now() + datetime.timedelta(days=settings.CARD_LINK_LIFETIME_DAYS)
    issued = 0
    for recipient in recipients.select_for_update():
        recipient.token_hash = hash_token(recipient.token)
        recipient.sign_token_hash = hash_token(recipient.sign_token)
        recipient.expires_at = expires_at
        recipient.save(update_fields=["token_hash", "sign_token_hash", "expires_at", "updated_at"])
        if recipient.email:
            notifications.queue(
                company=recipient.company,
                kind=notifications.Kind.CARD_LINK,
                to=recipient.email,
                context={"recipient_id": recipient.pk},
                idempotency_key=f"card-link:{recipient.pk}",
            )
        issued += 1
    return issued


def card_url(recipient: Recipient) -> str:
    from apps.companies.services import card_base_url

    return f"{card_base_url(recipient.company)}/w/{recipient.token}"


def sign_url(recipient: Recipient) -> str:
    from apps.companies.services import card_base_url

    return f"{card_base_url(recipient.company)}/s/{recipient.sign_token}"


def template_preview_url(template_version, company) -> str:
    from apps.companies.services import card_base_url

    from .preview import make_template_preview_token

    return f"{card_base_url(company)}/preview/{make_template_preview_token(template_version, company)}"


def template_thumbnail_url(template_version, company) -> str:
    """Screenshot generated by the cards build (cards/thumbnails), served by the Worker."""
    from apps.companies.services import card_base_url

    return f"{card_base_url(company)}/thumbnails/{template_version.ref}.jpg"


def preview_url(campaign: Campaign) -> str:
    from apps.companies.services import card_base_url

    from .preview import make_preview_token

    return f"{card_base_url(campaign.company)}/preview/{make_preview_token(campaign)}"


def find_recipient(token: str, company, *, kind: str = "card") -> Recipient | None:
    """Look a recipient up by raw token, scoped to the tenant resolved from the host.

    A token from company A never works on company B's domain.
    """
    if not is_well_formed(token):
        return None
    field = "token_hash" if kind == "card" else "sign_token_hash"
    return (
        Recipient.objects.for_company(company)
        .select_related("campaign", "campaign__template_version__template", "campaign__company")
        .filter(**{field: hash_token(token)})
        .first()
    )


# --- Card interactions (public API) --------------------------------------------


def register_open(recipient: Recipient) -> None:
    """Count an open. Called only from the card's JS POST, never on GET,
    so link scanners (Safe Links, Slack previews) do not inflate stats."""
    now = timezone.now()
    with transaction.atomic():
        Recipient.objects.filter(pk=recipient.pk).update(open_count=F("open_count") + 1, last_opened_at=now)
        Recipient.objects.filter(pk=recipient.pk, first_opened_at__isnull=True).update(first_opened_at=now)
        OpenEvent.objects.create(recipient=recipient)


class SignatureError(ValidationError):
    pass


def add_signature(recipient: Recipient, *, author_name: str, message: str) -> Signature:
    if not recipient.campaign.is_live or recipient.is_expired or recipient.anonymized_at:
        raise SignatureError("Tej kartki nie można już podpisać.")
    author_name, message = author_name.strip(), message.strip()
    if not author_name or not message:
        raise SignatureError("Podpis i życzenia są wymagane.")
    with transaction.atomic():
        locked = Recipient.objects.select_for_update().get(pk=recipient.pk)
        if locked.signatures.count() >= settings.MAX_SIGNATURES_PER_RECIPIENT:
            raise SignatureError("Osiągnięto limit podpisów dla tej kartki.")
        signature = Signature(
            company=recipient.company,
            recipient=locked,
            author_name=author_name,
            message=message,
        )
        signature.full_clean(exclude=["company", "recipient"])
        signature.save()
    return signature


def set_signature_hidden(signature: Signature, hidden: bool) -> None:
    signature.is_hidden = hidden
    signature.save(update_fields=["is_hidden", "updated_at"])


# --- Automatic occasion cards --------------------------------------------------


def create_occasion_cards(on: datetime.date | None = None) -> int:
    """Daily beat: create and send birthday / anniversary cards.

    Idempotent through the (employee, occasion, year) unique constraint —
    running the beat twice never sends a second card.
    """
    on = on or timezone.localdate()
    created = 0
    campaigns = Campaign.objects.filter(
        is_recurring=True, status=Status.SENDING, occasion__in=RECURRING_OCCASIONS
    ).select_related("company")
    for campaign in campaigns:
        if not campaign.company.is_active:
            continue
        for employee, years in _celebrants(campaign, on):
            created += _create_occasion_card(campaign, employee, on.year, years)
    return created


def _celebrants(campaign: Campaign, on: datetime.date):
    if campaign.occasion == Occasion.BIRTHDAY:
        for employee in people.celebrating_birthday(campaign.company, on):
            yield employee, employee.years_of_service(on)
    else:
        milestones = settings.ANNIVERSARY_MILESTONES
        for employee in people.celebrating_anniversary(campaign.company, on, milestones):
            yield employee, on.year - employee.hired_on.year


def _create_occasion_card(campaign, employee, year: int, years: int | None) -> int:
    try:
        with transaction.atomic():
            recipient = Recipient.objects.create(
                company=campaign.company,
                campaign=campaign,
                employee=employee,
                personalization=personalization_for(employee, years=years),
                email=employee.email,
                occasion=campaign.occasion,
                occasion_year=year,
            )
            issue_links(Recipient.objects.filter(pk=recipient.pk))
    except IntegrityError:
        return 0  # already created today (or by another campaign) — idempotent
    return 1


# --- GDPR ---------------------------------------------------------------------


def anonymize_recipients(recipients) -> int:
    """Scrub personal data; the link keeps working and shows a generic card."""
    now = timezone.now()
    ids = list(recipients.values_list("pk", flat=True))
    Signature.objects.filter(recipient_id__in=ids).delete()
    return Recipient.objects.filter(pk__in=ids).update(
        personalization={}, email="", employee=None, anonymized_at=now
    )


# --- Stats --------------------------------------------------------------------


@dataclass(frozen=True)
class CampaignStats:
    recipients: int
    issued: int
    opened: int
    signatures: int
    selections: int

    @property
    def open_rate(self) -> int:
        return round(100 * self.opened / self.issued) if self.issued else 0


def campaign_stats(campaign: Campaign) -> CampaignStats:
    agg = campaign.recipients.aggregate(
        total=Count("pk"),
        issued=Count("pk", filter=Q(token_hash__isnull=False)),
        opened=Count("pk", filter=Q(first_opened_at__isnull=False)),
        selections=Count("selection", distinct=True),
    )
    signatures = Signature.objects.filter(recipient__campaign=campaign, is_hidden=False).count()
    return CampaignStats(
        recipients=agg["total"],
        issued=agg["issued"],
        opened=agg["opened"],
        signatures=signatures,
        selections=agg["selections"],
    )
