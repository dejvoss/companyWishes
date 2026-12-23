"""Short-lived signed tokens for card previews shown in the HR panel.

Two kinds, both bound to the company (the Worker resolves the tenant from the host):
- campaign preview: the campaign's real content with a sample person;
- template preview: a catalogue template with sample content, before a campaign exists.
"""

from django.conf import settings
from django.core import signing

SALT = "cards.preview"


def make_preview_token(campaign) -> str:
    return signing.dumps({"c": campaign.pk, "co": campaign.company_id}, salt=SALT, compress=True)


def make_template_preview_token(template_version, company) -> str:
    return signing.dumps({"t": template_version.pk, "co": company.pk}, salt=SALT, compress=True)


def read_preview_token(token: str) -> dict | None:
    try:
        return signing.loads(token, salt=SALT, max_age=settings.CARD_PREVIEW_MAX_AGE)
    except signing.BadSignature:
        return None
