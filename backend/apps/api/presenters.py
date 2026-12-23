"""Build API payloads that match cards/schema/card-data.schema.json."""

from django.utils import timezone

from apps.cards import services as cards
from apps.cards.models import Campaign, Locale, Occasion, Recipient
from apps.gifts import services as gifts
from apps.gifts.models import PriceTier

# Shown in the HR panel preview instead of a real person.
SAMPLE_PERSONALIZATION = {
    "first_name": "Anna",
    "years": 5,
    "position": "Specjalistka",
    "department": "Marketing",
}


def absolute_url(request, file_field) -> str | None:
    return request.build_absolute_uri(file_field.url) if file_field else None


def company_out(request, company) -> dict:
    return {
        "name": company.name,
        "logo_url": absolute_url(request, company.logo),
        "colors": {"primary": company.primary_color, "accent": company.accent_color},
    }


def _sender(campaign: Campaign) -> str:
    company = campaign.company
    return campaign.sender_name or company.sender_name or company.name


def _recipient_out(campaign: Campaign, personalization: dict) -> dict:
    return {
        "first_name": personalization.get("first_name", ""),
        "years": personalization.get("years"),
        "headline": cards.render_text(campaign.headline, personalization),
        "message": cards.render_text(campaign.message, personalization),
        "sender": _sender(campaign),
    }


def _gift_out(request, campaign: Campaign, recipient: Recipient | None) -> dict:
    selection = getattr(recipient, "selection", None) if recipient else None
    # The preview always shows the catalogue; the card disables saving there.
    is_open = recipient is None or gifts.selection_is_open(campaign)
    options = gifts.available_products(campaign.price_tier) if is_open else []
    return {
        "deadline": campaign.selection_deadline.isoformat() if campaign.selection_deadline else None,
        "is_open": is_open,
        # Only the city: the link may have been forwarded, the address stays private.
        "selected": selection
        and {
            "option_id": str(selection.product_id),
            "name": selection.product_name,
            "city": selection.city,
            "is_default": selection.is_default,
        },
        "options": [
            {
                "id": str(p.pk),
                "name": p.name,
                "description": p.description,
                "image_url": absolute_url(request, p.image),
            }
            for p in options
        ],
    }


def _gift_visible(campaign: Campaign, recipient: Recipient | None) -> bool:
    if not (campaign.has_gifts and campaign.template_version.features.get("gift_picker")):
        return False
    return recipient is None or campaign.status not in (Campaign.Status.SENDING,)


def card_out(request, campaign: Campaign, recipient: Recipient | None) -> dict:
    """Full card payload. `recipient=None` → HR preview with a sample person."""
    version = campaign.template_version
    personalization = recipient.personalization if recipient else SAMPLE_PERSONALIZATION
    data = {
        "template": version.ref,
        "locale": campaign.locale,
        "company": company_out(request, campaign.company),
        "recipient": _recipient_out(campaign, personalization),
        "expires_at": recipient.expires_at.isoformat() if recipient and recipient.expires_at else None,
    }
    if recipient is None:
        data["preview"] = True
    if version.features.get("signatures"):
        data["signatures"] = (
            [
                {"author": s["author_name"], "text": s["message"]}
                for s in recipient.signatures.filter(is_hidden=False).values("author_name", "message")
            ]
            if recipient
            else []
        )
    if _gift_visible(campaign, recipient):
        data["gift"] = _gift_out(request, campaign, recipient)
    return data


def expired_out(request, campaign: Campaign) -> dict:
    """410 body: branding only, never personal data."""
    return {
        "template": campaign.template_version.ref,
        "locale": campaign.locale,
        "company": company_out(request, campaign.company),
    }


def sign_context_out(request, recipient: Recipient, *, can_sign: bool) -> dict:
    campaign = recipient.campaign
    return {
        "template": campaign.template_version.ref,
        "locale": campaign.locale,
        "company": company_out(request, campaign.company),
        "recipient": {"first_name": recipient.personalization.get("first_name", "")},
        "signature_count": recipient.signatures.filter(is_hidden=False).count(),
        "can_sign": can_sign,
    }


def is_expired(recipient: Recipient) -> bool:
    return recipient.anonymized_at is not None or (
        recipient.expires_at is not None and recipient.expires_at <= timezone.now()
    )


# Sample content for previewing a template before any campaign exists.
TEMPLATE_PREVIEW_TEXT = {
    Occasion.BIRTHDAY: (
        "Wszystkiego najlepszego, {first_name}!",
        "Dużo zdrowia, radości i samych dobrych dni.",
    ),
    Occasion.ANNIVERSARY: (
        "{years} lat razem — dziękujemy, {first_name}!",
        "Twoja praca i energia budują tę firmę.",
    ),
    Occasion.WELCOME: ("Witaj na pokładzie, {first_name}!", "Cieszymy się, że dołączasz do zespołu."),
    Occasion.HOLIDAY: ("Radosnych Świąt, {first_name}!", "Spokojnych, ciepłych Świąt i wszystkiego dobrego."),
    Occasion.THANKS: (
        "Dziękujemy, {first_name}!",
        "Za Twoją pracę i za to, że zawsze można na Ciebie liczyć.",
    ),
    Occasion.EVENT: (
        "Zaproszenie na wydarzenie firmowe",
        "Data, godzina i miejsce wydarzenia.\nDo zobaczenia!",
    ),
}
SAMPLE_SIGNATURES = [
    {"author": "Tomek", "text": "Wszystkiego dobrego!"},
    {"author": "Kasia", "text": "Brawo, tak trzymaj!"},
]


def template_preview_out(request, version, company) -> dict:
    """Catalogue template with sample content and the company's branding."""
    headline, message = TEMPLATE_PREVIEW_TEXT.get(
        version.template.occasion, TEMPLATE_PREVIEW_TEXT[Occasion.THANKS]
    )
    locale = Locale.PL if Locale.PL in version.locales else version.locales[0]
    data = {
        "template": version.ref,
        "locale": locale,
        "preview": True,
        "company": company_out(request, company),
        "recipient": {
            "first_name": SAMPLE_PERSONALIZATION["first_name"],
            "years": SAMPLE_PERSONALIZATION["years"],
            "headline": cards.render_text(headline, SAMPLE_PERSONALIZATION),
            "message": message,
            "sender": company.sender_name or company.name,
        },
        "expires_at": None,
    }
    if version.features.get("signatures"):
        data["signatures"] = SAMPLE_SIGNATURES
    tier = PriceTier.objects.filter(is_active=True).order_by("price").first()
    if version.features.get("gift_picker") and tier:
        data["gift"] = {
            "deadline": None,
            "is_open": True,
            "selected": None,
            "options": [
                {
                    "id": str(p.pk),
                    "name": p.name,
                    "description": p.description,
                    "image_url": absolute_url(request, p.image),
                }
                for p in gifts.available_products(tier)[:3]
            ],
        }
    return data
