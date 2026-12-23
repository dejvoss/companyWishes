import datetime

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.cards.models import OpenEvent, Recipient
from apps.core.retention import apply_retention
from apps.core.utils import csv_safe
from apps.fulfillment import services as fulfillment
from apps.fulfillment.clients import UnknownOutcomeError
from apps.fulfillment.models import Order

pytestmark = pytest.mark.django_db


def test_login_lockout(client, owner, settings):
    settings.LOGIN_MAX_ATTEMPTS = 2
    url = reverse("panel:login")
    for _ in range(2):
        client.post(url, {"username": owner.email, "password": "wrong"})
    response = client.post(url, {"username": owner.email, "password": "x" * 16})
    assert response.status_code == 200
    assert "Zbyt wiele" in response.content.decode()


def test_admin_hidden_outside_allowlist(rf):
    from apps.core.middleware import AdminAccessMiddleware

    with override_settings(ADMIN_ALLOWED_IPS=["10.0.0.0/8"]):
        middleware = AdminAccessMiddleware(lambda r: None)
    assert middleware(rf.get("/admin/", REMOTE_ADDR="1.2.3.4")).status_code == 404
    assert middleware(rf.get("/admin/", REMOTE_ADDR="10.1.2.3")) is None


@pytest.mark.parametrize("value", ["=HYPERLINK(1)", "+1", "-1", "@SUM(A1)"])
def test_csv_formula_injection_neutralised(value):
    assert csv_safe(value).startswith("'")


def test_raw_tokens_never_stored(live_campaign):
    recipient = live_campaign.recipients.get()
    stored = Recipient.objects.filter(pk=recipient.pk).values().get()
    assert recipient.token not in str(stored)
    assert recipient.sign_token not in str(stored)


def test_retention(live_campaign):
    recipient = live_campaign.recipients.get()
    old = timezone.now() - datetime.timedelta(days=120)
    OpenEvent.objects.create(recipient=recipient)
    OpenEvent.objects.update(created_at=old)
    Recipient.objects.filter(pk=recipient.pk).update(expires_at=timezone.now() - datetime.timedelta(days=1))
    result = apply_retention()
    assert result["open_events"] == 1 and result["recipients"] == 1
    recipient.refresh_from_db()
    assert recipient.personalization == {}


def test_unknown_outcome_goes_to_manual_queue(gift_campaign, monkeypatch, run_on_commit):
    from apps.cards import services as cards

    gift_campaign.selection_deadline = gift_campaign.created_at.date()
    gift_campaign.save(update_fields=["selection_deadline"])
    cards.transition(gift_campaign, "selection_closed", override_reason="test")

    class Timeout:
        def submit_order(self, order):
            raise UnknownOutcomeError("read timeout")

    monkeypatch.setattr(fulfillment, "get_client", lambda: Timeout())
    with run_on_commit():
        cards.transition(gift_campaign, "fulfilling")
    assert set(Order.objects.values_list("status", flat=True)) == {Order.Status.FAILED}

    # Orders are never created twice for the same selection.
    assert fulfillment.create_orders(gift_campaign) == 0


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}
