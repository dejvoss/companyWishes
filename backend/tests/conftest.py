import datetime
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.cards import services as cards
from apps.cards.models import Campaign, Template
from apps.companies.models import Membership, User
from apps.companies.services import create_company
from apps.gifts.models import PriceTier, Product, Supplier
from apps.people.models import Employee

WORKER_HEADERS = {"HTTP_X_WORKER_SECRET": "test-worker-secret"}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def make_company(db):
    def factory(slug="acme", **fields):
        return create_company(
            name=fields.pop("name", slug.title()),
            slug=slug,
            office_street="ul. Prosta 1",
            office_postal_code="00-001",
            office_city="Warszawa",
            **fields,
        )

    return factory


@pytest.fixture
def company(make_company):
    return make_company("acme")


@pytest.fixture
def other_company(make_company):
    return make_company("globex")


@pytest.fixture
def make_user(db):
    def factory(company, role=Membership.Role.OWNER, email=None):
        user = User.objects.create_user(email=email or f"{role}@{company.slug}.test", password="x" * 16)
        Membership.objects.create(user=user, company=company, role=role)
        return user

    return factory


@pytest.fixture
def owner(company, make_user):
    return make_user(company)


@pytest.fixture
def make_employee(db):
    counter = iter(range(1, 10_000))

    def factory(company, **fields):
        n = next(counter)
        defaults = {
            "external_id": f"emp{n}@{company.slug}.test",
            "email": f"emp{n}@{company.slug}.test",
            "first_name": f"Osoba{n}",
            "last_name": "Testowa",
        }
        return Employee.objects.create(company=company, **{**defaults, **fields})

    return factory


def make_manifest(slug, occasion, *, gift_picker=False, max_length=600, locales=("pl", "en")):
    return {
        "slug": slug,
        "version": 1,
        "occasion": occasion,
        "name": slug.replace("-", " ").title(),
        "locales": list(locales),
        "features": {"envelope": True, "signatures": True, "gift_picker": gift_picker, "actions": []},
        "fields": {
            "first_name": {"required": True},
            "years": {"required": False},
            "message": {"required": True, "max_length": max_length},
        },
        "brand": {
            "uses": ["--brand-primary", "--brand-accent", "logo"],
            "backgrounds": ["#fffdf8"],
            "min_contrast": "AA",
        },
    }


def make_template_version(manifest):
    from apps.cards.registry import sync_registry

    sync_registry({"published": [manifest]})
    return Template.objects.get(code=manifest["slug"]).latest_version


@pytest.fixture
def template_version(db):
    return make_template_version(make_manifest("birthday-confetti", "birthday"))


@pytest.fixture
def gift_template_version(db):
    return make_template_version(make_manifest("holiday-snow", "holiday", gift_picker=True))


@pytest.fixture
def tier(db):
    tier = PriceTier.objects.create(name="250", price=Decimal("250.00"))
    supplier = Supplier.objects.create(name="Hurt", code="hurt")
    Product.objects.create(
        tier=tier, supplier=supplier, name="Kawa", sku="K1", purchase_price=Decimal("150"), is_default=True
    )
    Product.objects.create(
        tier=tier, supplier=supplier, name="Herbata", sku="H1", purchase_price=Decimal("140")
    )
    return tier


@pytest.fixture
def make_campaign(template_version):
    def factory(company, **fields):
        defaults = {
            "name": "Kampania",
            "occasion": "birthday",
            "template_version": template_version,
            "headline": "Cześć {first_name}!",
            "message": "Treść",
        }
        return Campaign.objects.create(company=company, **{**defaults, **fields})

    return factory


@pytest.fixture
def run_on_commit(django_capture_on_commit_callbacks):
    """Execute transaction.on_commit callbacks (tasks, e-mails) inside the test transaction."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def live_campaign(company, make_campaign, make_employee, run_on_commit):
    """A paid, sending campaign with one recipient."""
    campaign = make_campaign(company)
    cards.add_recipients(campaign, [make_employee(company)])
    cards.transition(campaign, Campaign.Status.AWAITING_PAYMENT)
    cards.transition(campaign, Campaign.Status.PAID, override_reason="test")
    with run_on_commit():
        cards.transition(campaign, Campaign.Status.SENDING)
    return campaign


@pytest.fixture
def gift_campaign(company, make_campaign, make_employee, tier, gift_template_version):
    campaign = make_campaign(
        company,
        occasion="holiday",
        price_tier=tier,
        template_version=gift_template_version,
        selection_deadline=timezone.localdate() + datetime.timedelta(days=10),
    )
    cards.add_recipients(campaign, [make_employee(company), make_employee(company)])
    cards.transition(campaign, Campaign.Status.AWAITING_PAYMENT)
    cards.transition(campaign, Campaign.Status.PAID, override_reason="test")
    cards.transition(campaign, Campaign.Status.SENDING)
    cards.transition(campaign, Campaign.Status.SELECTION_OPEN)
    return campaign


def api_host(company):
    return company.primary_domain.host
