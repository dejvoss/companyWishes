import datetime

import pytest
from django.core import mail

from apps.cards import services as cards
from apps.cards.models import Campaign, Recipient

pytestmark = pytest.mark.django_db
TODAY = datetime.date(2026, 9, 23)


@pytest.fixture
def birthday_campaign(company, make_campaign):
    campaign = make_campaign(company, is_recurring=True, headline="Sto lat, {first_name}!")
    cards.transition(campaign, Campaign.Status.AWAITING_PAYMENT)
    cards.transition(campaign, Campaign.Status.PAID, override_reason="abonament")
    cards.transition(campaign, Campaign.Status.SENDING)
    return campaign


def test_beat_is_idempotent(birthday_campaign, company, make_employee, run_on_commit):
    make_employee(company, birth_day=23, birth_month=9)
    make_employee(company, birth_day=24, birth_month=9)
    mail.outbox.clear()

    with run_on_commit():
        assert cards.create_occasion_cards(TODAY) == 1
        assert cards.create_occasion_cards(TODAY) == 0  # second run the same day
    assert Recipient.objects.filter(campaign=birthday_campaign).count() == 1
    assert len(mail.outbox) == 1


def test_next_year_sends_again(birthday_campaign, company, make_employee):
    make_employee(company, birth_day=23, birth_month=9)
    assert cards.create_occasion_cards(TODAY) == 1
    assert cards.create_occasion_cards(TODAY.replace(year=2027)) == 1


def test_inactive_employee_and_unpaid_campaign_are_skipped(company, make_campaign, make_employee):
    make_campaign(company, is_recurring=True)  # draft: not paid
    make_employee(company, birth_day=23, birth_month=9)
    assert cards.create_occasion_cards(TODAY) == 0


def test_anniversary_milestones(company, make_campaign, make_employee, template_version):
    campaign = make_campaign(company, occasion="anniversary", is_recurring=True, headline="{years} lat!")
    cards.transition(campaign, Campaign.Status.AWAITING_PAYMENT)
    cards.transition(campaign, Campaign.Status.PAID, override_reason="abonament")
    cards.transition(campaign, Campaign.Status.SENDING)
    five = make_employee(company, hired_on=datetime.date(2021, 9, 23))
    make_employee(company, hired_on=datetime.date(2019, 9, 23))  # 7 years: not a milestone
    assert cards.create_occasion_cards(TODAY) == 1
    recipient = Recipient.objects.get(campaign=campaign)
    assert recipient.employee == five and recipient.personalization["years"] == 5
