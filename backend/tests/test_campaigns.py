from decimal import Decimal

import pytest
from django.core import mail
from django.core.exceptions import PermissionDenied

from apps.billing import services as billing
from apps.cards import services as cards
from apps.cards.models import Campaign, CampaignTransition
from apps.core.tokens import hash_token

pytestmark = pytest.mark.django_db
Status = Campaign.Status


def test_cannot_skip_states(company, make_campaign):
    campaign = make_campaign(company)
    with pytest.raises(cards.TransitionError):
        cards.transition(campaign, Status.SENDING)


def test_submit_requires_recipients(company, make_campaign):
    with pytest.raises(cards.TransitionError, match="odbiorcę"):
        cards.transition(make_campaign(company), Status.AWAITING_PAYMENT)


def test_paid_requires_prepayment(company, make_campaign, make_employee):
    campaign = make_campaign(company)
    cards.add_recipients(campaign, [make_employee(company)])
    cards.transition(campaign, Status.AWAITING_PAYMENT)
    with pytest.raises(cards.TransitionError, match="przedpłaty"):
        cards.transition(campaign, Status.PAID)

    invoice = billing.create_prepayment_invoice(campaign, unit_net=Decimal("100"))
    billing.register_payment(invoice, amount=Decimal("50"), received_at="2026-09-01")
    campaign.refresh_from_db()
    assert campaign.status == Status.AWAITING_PAYMENT  # partial payment is not enough

    billing.register_payment(invoice, amount=invoice.total_gross - Decimal("50"), received_at="2026-09-02")
    campaign.refresh_from_db()
    assert campaign.status == Status.PAID


def test_hr_cannot_mark_paid(company, make_campaign, make_employee):
    campaign = make_campaign(company)
    cards.add_recipients(campaign, [make_employee(company)])
    cards.transition(campaign, Status.AWAITING_PAYMENT, hr_only=True)
    with pytest.raises(cards.TransitionError):
        cards.transition(campaign, Status.PAID, override_reason="x", hr_only=True)


def test_sending_issues_hashed_links_and_emails(live_campaign):
    recipient = live_campaign.recipients.get()
    assert recipient.token_hash == hash_token(recipient.token)
    assert recipient.token not in recipient.token_hash
    assert recipient.expires_at is not None
    assert len(mail.outbox) == 1
    assert recipient.token in mail.outbox[0].body


def test_transitions_are_audited(live_campaign):
    path = list(CampaignTransition.objects.filter(campaign=live_campaign).values_list("to_status", flat=True))
    assert path == [Status.AWAITING_PAYMENT, Status.PAID, Status.SENDING]
    assert "override" in CampaignTransition.objects.get(to_status=Status.PAID).note


def test_campaign_not_editable_after_submit(company, make_campaign, make_employee):
    campaign = make_campaign(company)
    cards.add_recipients(campaign, [make_employee(company)])
    cards.transition(campaign, Status.AWAITING_PAYMENT)
    with pytest.raises(PermissionDenied):
        cards.add_recipients(campaign, [make_employee(company)])


def test_add_recipients_is_idempotent_and_tenant_safe(company, other_company, make_campaign, make_employee):
    campaign = make_campaign(company)
    mine, foreign = make_employee(company), make_employee(other_company)
    assert cards.add_recipients(campaign, [mine, foreign]) == 1
    assert cards.add_recipients(campaign, [mine]) == 0


def test_placeholders_are_safe():
    assert cards.render_text("Hej {first_name} {0.__class__} {secret}", {"first_name": "Ala"}) == (
        "Hej Ala {0.__class__} {secret}"
    )


def test_gift_flow_default_selection_and_orders(gift_campaign, run_on_commit):
    from apps.fulfillment.models import Order
    from apps.gifts.models import Selection

    gift_campaign.selection_deadline = gift_campaign.created_at.date()
    gift_campaign.save(update_fields=["selection_deadline"])
    cards.transition(gift_campaign, Status.SELECTION_CLOSED, override_reason="test")
    selections = Selection.objects.filter(recipient__campaign=gift_campaign)
    assert selections.count() == 2 and all(s.is_default for s in selections)
    assert all(s.street == "ul. Prosta 1" for s in selections)

    with run_on_commit():
        cards.transition(gift_campaign, Status.FULFILLING)
    orders = Order.objects.filter(campaign=gift_campaign)
    assert orders.count() == 2
    assert set(orders.values_list("status", flat=True)) == {Order.Status.SENT}  # eager dummy backend
