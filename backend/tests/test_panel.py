import pytest
from django.urls import reverse

from apps.cards.models import Campaign
from apps.companies.models import Membership
from apps.people.models import Employee

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, owner):
    client.force_login(owner)
    return client


def test_login_required(client):
    response = client.get(reverse("panel:dashboard"))
    assert response.status_code == 302 and "/login/" in response["Location"]


def test_dashboard_renders(logged_in):
    assert logged_in.get(reverse("panel:dashboard")).status_code == 200


@pytest.mark.parametrize(
    "url_name",
    ["panel:employee_edit", "panel:employee_delete"],
)
def test_cannot_reach_other_tenants_employee(logged_in, other_company, make_employee, url_name):
    foreign = make_employee(other_company)
    assert logged_in.get(reverse(url_name, args=[foreign.pk])).status_code == 404


def test_cannot_reach_other_tenants_campaign(logged_in, other_company, make_campaign):
    foreign = make_campaign(other_company)
    for name in ("panel:campaign", "panel:campaign_edit", "panel:campaign_links"):
        assert logged_in.get(reverse(name, args=[foreign.pk])).status_code == 404
    response = logged_in.post(reverse("panel:campaign_transition", args=[foreign.pk]), {"target": "archived"})
    assert response.status_code == 404


def test_lists_only_show_own_data(logged_in, company, other_company, make_employee, make_campaign):
    make_employee(company, first_name="Moja")
    make_employee(other_company, first_name="Obca")
    make_campaign(other_company, name="Obca kampania")
    employees = logged_in.get(reverse("panel:employees")).content.decode()
    assert "Moja" in employees and "Obca" not in employees
    assert "Obca kampania" not in logged_in.get(reverse("panel:campaigns")).content.decode()


def test_session_company_switch_cannot_escape_memberships(logged_in, other_company):
    logged_in.post(reverse("panel:switch_company"), {"company_id": other_company.pk})
    response = logged_in.get(reverse("panel:dashboard"))
    assert response.context["company"] != other_company


def test_viewer_cannot_edit(client, company, make_user):
    viewer = make_user(company, role=Membership.Role.VIEWER)
    client.force_login(viewer)
    assert client.get(reverse("panel:employee_create")).status_code == 403
    assert client.get(reverse("panel:settings")).status_code == 403


def test_create_campaign_and_submit(logged_in, company, make_employee, template_version):
    make_employee(company)
    response = logged_in.post(
        reverse("panel:campaign_create"),
        {
            "name": "Urodziny Q4",
            "occasion": "birthday",
            "template": template_version.template_id,
            "headline": "Sto lat {first_name}",
            "message": "Wszystkiego dobrego",
            "locale": "pl",
        },
    )
    assert response.status_code == 302
    campaign = Campaign.objects.for_company(company).get()
    logged_in.post(reverse("panel:campaign_add_recipients", args=[campaign.pk]), {"mode": "all"})
    assert campaign.recipients.count() == 1
    logged_in.post(reverse("panel:campaign_transition", args=[campaign.pk]), {"target": "awaiting_payment"})
    campaign.refresh_from_db()
    assert campaign.status == Campaign.Status.AWAITING_PAYMENT
    # HR cannot push it further (e.g. mark as paid)
    logged_in.post(reverse("panel:campaign_transition", args=[campaign.pk]), {"target": "paid"})
    campaign.refresh_from_db()
    assert campaign.status == Campaign.Status.AWAITING_PAYMENT


def test_links_export_only_when_live(logged_in, company, make_campaign, live_campaign):
    draft = make_campaign(company)
    assert logged_in.get(reverse("panel:campaign_links", args=[draft.pk])).status_code == 403
    response = logged_in.get(reverse("panel:campaign_links", args=[live_campaign.pk]))
    assert response.status_code == 200
    recipient = live_campaign.recipients.get()
    assert recipient.token in response.content.decode()


def test_employee_crud(logged_in, company):
    response = logged_in.post(
        reverse("panel:employee_create"),
        {
            "first_name": "Ewa",
            "last_name": "Nowak",
            "email": "ewa@x.pl",
            "external_id": "ewa@x.pl",
            "birthday": "05.11",
            "is_active": "on",
        },
    )
    assert response.status_code == 302
    employee = Employee.objects.for_company(company).get()
    assert (employee.birth_day, employee.birth_month) == (5, 11)
    duplicate = logged_in.post(
        reverse("panel:employee_create"),
        {
            "first_name": "Ewa2",
            "external_id": "ewa@x.pl",
            "is_active": "on",
        },
    )
    assert duplicate.status_code == 200 and "już istnieje" in duplicate.content.decode()


def test_csp_header_present(logged_in):
    response = logged_in.get(reverse("panel:dashboard"))
    assert "script-src 'self' 'nonce-" in response["Content-Security-Policy"]


def test_campaign_form_shows_template_gallery(logged_in, template_version, gift_template_version):
    response = logged_in.get(reverse("panel:campaign_create"))
    gallery = response.context["template_gallery"]
    assert {item["name"] for item in gallery} == {"Birthday Confetti", "Holiday Snow"}
    gift = next(item for item in gallery if item["occasion"] == "holiday")
    assert "Wybór prezentu" in gift["features"]
    assert gift["thumbnail_url"].endswith("/thumbnails/holiday-snow@1.jpg")
    assert "/preview/" in gift["preview_url"]
    html = response.content.decode()
    assert 'type="radio"' in html and "data-template-filter" in html


def test_campaign_requires_template_choice(logged_in, template_version):
    response = logged_in.post(
        reverse("panel:campaign_create"),
        {"name": "X", "headline": "H", "message": "M", "locale": "pl"},
    )
    assert response.status_code == 200
    assert "Wybierz szablon kartki." in response.content.decode()
