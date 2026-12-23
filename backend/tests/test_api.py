import datetime
from decimal import Decimal

import pytest
from django.core import mail
from django.utils import timezone
from jsonschema import Draft202012Validator

from apps.cards.models import Campaign, OpenEvent, Recipient
from apps.cards.preview import make_preview_token
from apps.cards.registry import load_schema
from apps.gifts.models import PriceTier, Product, Supplier

from .conftest import WORKER_HEADERS, api_host

pytestmark = pytest.mark.django_db


def contract(definition: str | None = None) -> Draft202012Validator:
    """Validator for cards/schema/card-data.schema.json — the shared API contract."""
    schema = load_schema("card-data.schema.json")
    if definition:
        schema = {**schema["$defs"][definition], "$defs": schema["$defs"]}
    return Draft202012Validator(schema)


def assert_contract(body: dict, definition: str | None = None) -> None:
    errors = [f"{list(e.path)}: {e.message}" for e in contract(definition).iter_errors(body)]
    assert not errors, errors


def get(client, company, path, **extra):
    return client.get(f"/api{path}", HTTP_X_FORWARDED_HOST=api_host(company), **WORKER_HEADERS, **extra)


def post(client, company, path, data=None, **extra):
    return client.post(
        f"/api{path}",
        data=data or {},
        content_type="application/json",
        HTTP_X_FORWARDED_HOST=api_host(company),
        **WORKER_HEADERS,
        **extra,
    )


def test_requires_worker_secret(client, live_campaign):
    recipient = live_campaign.recipients.get()
    response = client.get(
        f"/api/r/{recipient.token}",
        HTTP_X_FORWARDED_HOST=api_host(live_campaign.company),
        HTTP_X_WORKER_SECRET="wrong",
    )
    assert response.status_code == 401


def test_unknown_domain_is_404(client, live_campaign):
    recipient = live_campaign.recipients.get()
    response = client.get(
        f"/api/r/{recipient.token}", HTTP_X_FORWARDED_HOST="nope.example.test", **WORKER_HEADERS
    )
    assert response.status_code == 404


def test_card_matches_contract_and_is_private(client, live_campaign):
    recipient = live_campaign.recipients.get()
    response = get(client, live_campaign.company, f"/r/{recipient.token}")
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    body = response.json()
    assert_contract(body)
    assert body["template"] == "birthday-confetti@1"
    assert body["recipient"]["headline"] == f"Cześć {recipient.personalization['first_name']}!"
    assert body["signatures"] == []
    assert "gift" not in body  # the campaign has no gifts


def test_token_does_not_work_on_another_tenant(client, live_campaign, other_company):
    recipient = live_campaign.recipients.get()
    assert get(client, other_company, f"/r/{recipient.token}").status_code == 404


def test_sign_token_and_card_token_are_not_interchangeable(client, live_campaign):
    recipient = live_campaign.recipients.get()
    assert get(client, live_campaign.company, f"/r/{recipient.sign_token}").status_code == 404
    assert get(client, live_campaign.company, f"/r/{recipient.token}/sign").status_code == 404


def test_links_do_not_work_before_payment(client, company, make_campaign, make_employee):
    from apps.cards import services as cards

    campaign = make_campaign(company)
    cards.add_recipients(campaign, [make_employee(company)])
    recipient = campaign.recipients.get()
    assert recipient.token_hash is None
    assert get(client, company, f"/r/{recipient.token}").status_code == 404


def test_get_does_not_count_open_only_post_does(client, live_campaign):
    recipient = live_campaign.recipients.get()
    get(client, live_campaign.company, f"/r/{recipient.token}")
    recipient.refresh_from_db()
    assert recipient.open_count == 0

    assert post(client, live_campaign.company, f"/r/{recipient.token}/open").status_code == 204
    recipient.refresh_from_db()
    assert recipient.open_count == 1 and recipient.first_opened_at is not None
    assert OpenEvent.objects.filter(recipient=recipient).count() == 1


def test_expired_link_is_410_with_branding_only(client, live_campaign):
    recipient = live_campaign.recipients.get()
    Recipient.objects.filter(pk=recipient.pk).update(expires_at=timezone.now() - datetime.timedelta(days=1))
    response = get(client, live_campaign.company, f"/r/{recipient.token}")
    assert response.status_code == 410
    body = response.json()
    assert_contract(body, "expired")
    assert recipient.personalization["first_name"] not in response.content.decode()


def test_signature_flow(client, live_campaign):
    recipient = live_campaign.recipients.get()
    context = get(client, live_campaign.company, f"/r/{recipient.sign_token}/sign")
    assert_contract(context.json(), "signContext")
    response = post(
        client,
        live_campaign.company,
        f"/r/{recipient.sign_token}/sign",
        {"author_name": "Kasia", "message": "Sto lat!"},
    )
    assert response.status_code == 201
    body = get(client, live_campaign.company, f"/r/{recipient.token}").json()
    assert body["signatures"] == [{"author": "Kasia", "text": "Sto lat!"}]


def test_signature_limit(client, live_campaign, settings):
    settings.MAX_SIGNATURES_PER_RECIPIENT = 1
    recipient = live_campaign.recipients.get()
    path = f"/r/{recipient.sign_token}/sign"
    assert post(client, live_campaign.company, path, {"author_name": "A", "message": "x"}).status_code == 201
    assert post(client, live_campaign.company, path, {"author_name": "B", "message": "y"}).status_code == 422


ADDRESS = {"full_name": "Anna Nowak", "street": "ul. Długa 1", "postal_code": "00-950", "city": "Warszawa"}


def test_gift_contract_selection_and_address_change_notification(client, gift_campaign, run_on_commit):
    recipient = gift_campaign.recipients.first()
    body = get(client, gift_campaign.company, f"/r/{recipient.token}").json()
    assert_contract(body)
    assert body["gift"]["is_open"] and len(body["gift"]["options"]) == 2

    product = Product.objects.get(sku="H1")
    path = f"/r/{recipient.token}/select"
    mail.outbox.clear()
    with run_on_commit():
        response = post(client, gift_campaign.company, path, {"product_id": product.pk, **ADDRESS})
    assert response.status_code == 200
    assert len(mail.outbox) == 0  # first choice: no alert

    changed = {**ADDRESS, "city": "Kraków"}
    with run_on_commit():
        response = post(client, gift_campaign.company, path, {"product_id": product.pk, **changed})
    assert response.status_code == 200
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [recipient.email]

    selected = get(client, gift_campaign.company, f"/r/{recipient.token}").json()["gift"]["selected"]
    assert selected == {
        "option_id": str(product.pk),
        "name": "Herbata",
        "city": "Kraków",
        "is_default": False,
    }


def test_selection_locked_after_deadline(client, gift_campaign):
    gift_campaign.selection_deadline = timezone.localdate() - datetime.timedelta(days=1)
    gift_campaign.save(update_fields=["selection_deadline"])
    recipient = gift_campaign.recipients.first()
    product = Product.objects.get(sku="K1")
    response = post(
        client, gift_campaign.company, f"/r/{recipient.token}/select", {"product_id": product.pk, **ADDRESS}
    )
    assert response.status_code == 422


def test_cannot_select_product_from_another_tier(client, gift_campaign):
    other_tier = PriceTier.objects.create(name="500", price=Decimal("500"))
    foreign = Product.objects.create(
        tier=other_tier,
        supplier=Supplier.objects.first(),
        name="Drogi",
        sku="D1",
        purchase_price=Decimal("400"),
    )
    recipient = gift_campaign.recipients.first()
    response = post(
        client, gift_campaign.company, f"/r/{recipient.token}/select", {"product_id": foreign.pk, **ADDRESS}
    )
    assert response.status_code == 422


def test_preview_is_signed_and_tenant_scoped(client, gift_campaign, other_company, make_campaign):
    token = make_preview_token(gift_campaign)
    response = get(client, gift_campaign.company, f"/preview/{token}")
    assert response.status_code == 200
    body = response.json()
    assert_contract(body)
    assert body["preview"] is True and body["recipient"]["first_name"] == "Anna"

    assert get(client, other_company, f"/preview/{token}").status_code == 404
    assert get(client, gift_campaign.company, f"/preview/{token}x").status_code == 404


def test_preview_token_expires(client, live_campaign, settings):
    settings.CARD_PREVIEW_MAX_AGE = -1
    token = make_preview_token(live_campaign)
    assert get(client, live_campaign.company, f"/preview/{token}").status_code == 404


def test_rate_limit(client, live_campaign, settings):
    from apps.api.api import WRITE_THROTTLE

    throttle = WRITE_THROTTLE[0]
    throttle.num_requests, throttle.duration = 2, 60
    try:
        recipient = live_campaign.recipients.get()
        path = f"/r/{recipient.token}/open"
        codes = [post(client, live_campaign.company, path).status_code for _ in range(3)]
        assert codes == [204, 204, 429]
    finally:
        throttle.num_requests, throttle.duration = throttle.parse_rate(settings.API_THROTTLE_RATES["write"])


def test_campaign_must_fit_template(company, make_campaign, template_version, tier):
    from django.core.exceptions import ValidationError

    campaign = Campaign(
        company=company,
        name="X",
        occasion="birthday",
        template_version=template_version,
        headline="h",
        message="m" * 601,
        locale="pl",
        price_tier=tier,
        selection_deadline=timezone.localdate() + datetime.timedelta(days=5),
    )
    with pytest.raises(ValidationError) as exc:
        campaign.full_clean()
    assert {"price_tier", "message"} <= set(exc.value.message_dict)


def test_template_preview_matches_contract_and_is_tenant_scoped(
    client, company, other_company, gift_template_version, tier
):
    from apps.cards.preview import make_template_preview_token

    token = make_template_preview_token(gift_template_version, company)
    response = get(client, company, f"/preview/{token}")
    assert response.status_code == 200
    body = response.json()
    assert_contract(body)
    assert body["template"] == "holiday-snow@1" and body["preview"] is True
    assert body["company"]["name"] == company.name
    assert len(body["gift"]["options"]) == 2
    assert get(client, other_company, f"/preview/{token}").status_code == 404
