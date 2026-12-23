import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.people import services as people
from apps.people.models import Employee

pytestmark = pytest.mark.django_db


def csv_file(text: str, encoding="utf-8"):
    return SimpleUploadedFile("people.csv", text.encode(encoding), content_type="text/csv")


CSV = (
    "external_id;imię;nazwisko;email;dział;urodziny;hired_on\n"
    "a@x.pl;Anna;Nowak;a@x.pl;IT;24.06.1990;2019-03-01\n"
    "b@x.pl;Bartek;Lis;b@x.pl;HR;01.02;\n"
)


def test_import_creates_then_upserts(company):
    result = people.import_employees_csv(company, csv_file(CSV))
    assert (result.created, result.updated, result.errors) == (2, 0, [])

    result = people.import_employees_csv(company, csv_file(CSV.replace("Nowak", "Nowak-Kowalska")))
    assert (result.created, result.updated) == (0, 2)
    assert Employee.objects.for_company(company).count() == 2
    assert Employee.objects.get(external_id="a@x.pl").last_name == "Nowak-Kowalska"


def test_birth_year_is_discarded(company):
    people.import_employees_csv(company, csv_file(CSV))
    anna = Employee.objects.get(external_id="a@x.pl")
    assert (anna.birth_day, anna.birth_month) == (24, 6)
    assert not any("1990" in str(v) for v in anna.__dict__.values())


def test_invalid_rows_abort_whole_import(company):
    bad = CSV + "c@x.pl;Celina;;;;31.02;\n" + "a@x.pl;Dup;;;;;\n"
    result = people.import_employees_csv(company, csv_file(bad))
    assert not result.ok
    assert len(result.errors) == 2
    assert Employee.objects.for_company(company).count() == 0


def test_missing_required_column(company):
    with pytest.raises(people.CsvImportError):
        people.import_employees_csv(company, csv_file("name;email\nA;a@x.pl\n"))


def test_cp1250_and_comma_delimiter(company):
    text = "external_id,first_name,last_name\n1,Łucja,Żak\n"
    result = people.import_employees_csv(company, csv_file(text, encoding="cp1250"))
    assert result.created == 1
    assert Employee.objects.get().first_name == "Łucja"


def test_imports_are_tenant_scoped(company, other_company):
    people.import_employees_csv(company, csv_file(CSV))
    people.import_employees_csv(other_company, csv_file(CSV))
    assert Employee.objects.for_company(company).count() == 2
    assert Employee.objects.for_company(other_company).count() == 2


def test_deactivate_missing(company):
    people.import_employees_csv(company, csv_file(CSV))
    only_anna = "external_id;first_name\na@x.pl;Anna\n"
    result = people.import_employees_csv(company, csv_file(only_anna), deactivate_missing=True)
    assert result.deactivated == 1
    assert not Employee.objects.get(external_id="b@x.pl").is_active


def test_leap_day_birthdays_celebrated_on_28th(company, make_employee):
    leap = make_employee(company, birth_day=29, birth_month=2)
    assert leap in people.celebrating_birthday(company, datetime.date(2027, 2, 28))
    assert leap not in people.celebrating_birthday(company, datetime.date(2028, 2, 28))
    assert leap in people.celebrating_birthday(company, datetime.date(2028, 2, 29))


def test_delete_employee_scrubs_cards(live_campaign):
    recipient = live_campaign.recipients.get()
    people.delete_employee(recipient.employee)
    recipient.refresh_from_db()
    assert recipient.personalization == {} and recipient.email == "" and recipient.anonymized_at
