import datetime
import secrets
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.billing import services as billing
from apps.cards import services as cards
from apps.cards.models import Campaign, Template
from apps.companies.models import Company, Membership, User
from apps.companies.services import create_company
from apps.gifts.models import PriceTier, Product, Supplier
from apps.people.models import Employee

EMPLOYEES = [
    ("anna.nowak", "Anna", "Nowak", "Specjalistka ds. marketingu", "Marketing", 0, 2019),
    ("piotr.kowalski", "Piotr", "Kowalski", "Programista", "IT", 3, 2016),
    ("magda.wisniewska", "Magdalena", "Wiśniewska", "Księgowa", "Finanse", 9, 2021),
    ("tomasz.lewandowski", "Tomasz", "Lewandowski", "Kierownik projektu", "IT", 15, 2011),
    ("ola.zielinska", "Aleksandra", "Zielińska", "HR Business Partner", "HR", 22, 2024),
]


class Command(BaseCommand):
    help = "Create a demo company with data for local development (DEBUG only)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo działa tylko z DEBUG=True.")
        if Company.objects.filter(slug="demo-firma").exists():
            raise CommandError("Dane demo już istnieją (firma „demo-firma”).")
        if Template.objects.filter(code__in=["birthday-confetti", "holiday-snow"]).count() < 2:
            try:
                call_command("sync_templates", include_drafts=True, stdout=self.stdout)
            except CommandError as exc:
                raise CommandError(
                    f"{exc}\nNajpierw zbuduj kartki: cd ../cards && npm install && npm run build"
                ) from exc
        password = secrets.token_urlsafe(12)
        with transaction.atomic():
            user = User.objects.create_user(email="hr@demo.localhost", password=password, first_name="Hania")
            company = create_company(
                name="Demo Firma sp. z o.o.",
                slug="demo-firma",
                owner=user,
                sender_name="Zespół Demo Firmy",
                office_street="ul. Prosta 1",
                office_postal_code="00-001",
                office_city="Warszawa",
            )
            today = timezone.localdate()
            employees = []
            for ext, first, last, position, dept, day_offset, hired_year in EMPLOYEES:
                bday = today + datetime.timedelta(days=day_offset)
                employees.append(
                    Employee.objects.create(
                        company=company,
                        external_id=f"{ext}@demo.localhost",
                        email=f"{ext}@demo.localhost",
                        first_name=first,
                        last_name=last,
                        position=position,
                        department=dept,
                        birth_day=bday.day,
                        birth_month=bday.month,
                        hired_on=datetime.date(hired_year, today.month, min(today.day, 28)),
                    )
                )
            tier = PriceTier.objects.create(name="Paczka 250 zł", price=Decimal("250.00"))
            supplier = Supplier.objects.create(name="Hurtownia Demo", code="demo")
            for name, sku, default in [
                ("Zestaw kawowy z młynkiem", "KAWA-01", True),
                ("Zestaw kosmetyków naturalnych", "KOSM-02", False),
                ("Koc i kubek termiczny", "DOM-03", False),
            ]:
                Product.objects.create(
                    tier=tier,
                    supplier=supplier,
                    name=name,
                    sku=sku,
                    is_default=default,
                    purchase_price=Decimal("160.00"),
                    description="Przykładowy produkt demo.",
                )

            holiday = Template.objects.get(code="holiday-snow").latest_version
            campaign = Campaign.objects.create(
                company=company,
                name="Święta 2026",
                occasion="holiday",
                template_version=holiday,
                created_by=user,
                headline="Wesołych Świąt, {first_name}!",
                message="Dziękujemy za ten rok.\nWybierz prezent pod kartką — wyślemy go pod wskazany adres.",
                price_tier=tier,
                selection_deadline=today + datetime.timedelta(days=30),
            )
            cards.add_recipients(campaign, employees)
            cards.transition(campaign, Campaign.Status.AWAITING_PAYMENT, actor=user)
            invoice = billing.create_prepayment_invoice(campaign)
            billing.register_payment(invoice, amount=invoice.total_gross, received_at=today)
            cards.transition(campaign, Campaign.Status.SENDING)
            cards.transition(campaign, Campaign.Status.SELECTION_OPEN)

            birthday = Template.objects.get(code="birthday-confetti").latest_version
            auto = Campaign.objects.create(
                company=company,
                name="Urodziny (automatycznie)",
                occasion="birthday",
                template_version=birthday,
                is_recurring=True,
                created_by=user,
                headline="Sto lat, {first_name}!",
                message="Wszystkiego najlepszego od całego zespołu!",
            )
            cards.transition(auto, Campaign.Status.AWAITING_PAYMENT, actor=user)
            cards.transition(auto, Campaign.Status.PAID, override_reason="demo — abonament")
            cards.transition(auto, Campaign.Status.SENDING)
            cards.create_occasion_cards(today)

        Membership.objects.get(user=user)  # sanity
        recipient = campaign.recipients.first()
        self.stdout.write(self.style.SUCCESS("Dane demo utworzone.\n"))
        self.stdout.write(f"  Panel:    {settings.PANEL_BASE_URL}/login/")
        self.stdout.write(f"  Login:    {user.email}")
        self.stdout.write(f"  Hasło:    {password}   (wyświetlane tylko raz)")
        self.stdout.write(f"  Kartka:   {cards.card_url(recipient)}")
        self.stdout.write(f"  Podpisy:  {cards.sign_url(recipient)}")
