import calendar
import csv
import datetime
import io
from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .models import Employee

# Canonical field → accepted header spellings (case/diacritics-insensitive).
HEADER_ALIASES = {
    "external_id": {"external_id", "id", "identyfikator", "email_id"},
    "first_name": {"first_name", "imie", "imię"},
    "last_name": {"last_name", "nazwisko"},
    "email": {"email", "e-mail", "mail"},
    "position": {"position", "stanowisko"},
    "department": {"department", "dzial", "dział"},
    "birthday": {"birthday", "urodziny", "data_urodzenia", "data urodzenia"},
    "hired_on": {"hired_on", "data_zatrudnienia", "data zatrudnienia", "zatrudniony"},
}
REQUIRED_COLUMNS = ("external_id", "first_name")
TEMPLATE_HEADER = [
    "external_id",
    "first_name",
    "last_name",
    "email",
    "position",
    "department",
    "birthday",
    "hired_on",
]
UPDATABLE_FIELDS = [
    "first_name",
    "last_name",
    "email",
    "position",
    "department",
    "birth_day",
    "birth_month",
    "hired_on",
    "is_active",
]


class _SemicolonDialect(csv.excel):
    delimiter = ";"


class CsvImportError(Exception):
    """The file as a whole cannot be processed (encoding, headers, size)."""


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_birthday(value: str) -> tuple[int, int] | tuple[None, None]:
    """Accepts DD.MM, DD-MM, DD.MM.YYYY, YYYY-MM-DD. The year is discarded."""
    value = value.strip()
    if not value:
        return None, None
    parts = value.replace("/", ".").replace("-", ".").split(".")
    try:
        if len(parts) == 3 and len(parts[0]) == 4:
            _, month, day = (int(p) for p in parts)
        elif len(parts) in (2, 3):
            day, month = int(parts[0]), int(parts[1])
        else:
            raise ValueError
    except ValueError:
        raise ValidationError(f"nieprawidłowa data urodzin „{value}” (oczekiwano DD.MM)") from None
    if not (1 <= month <= 12) or not (1 <= day <= calendar.monthrange(2024, month)[1]):
        raise ValidationError(f"data urodzin „{value}” nie istnieje")
    return day, month


def parse_date(value: str) -> datetime.date | None:
    value = value.strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValidationError(f"nieprawidłowa data „{value}” (oczekiwano RRRR-MM-DD)")


def _normalize(header: str) -> str:
    return header.strip().lower().replace("﻿", "")


def _map_headers(headers: list[str]) -> dict[str, int]:
    mapping = {}
    for index, raw in enumerate(headers):
        name = _normalize(raw)
        for canonical, aliases in HEADER_ALIASES.items():
            if name in aliases:
                mapping[canonical] = index
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping]
    if missing:
        raise CsvImportError(f"Brak wymaganych kolumn: {', '.join(missing)}.")
    return mapping


def _read_rows(uploaded_file) -> tuple[dict[str, int], list[list[str]]]:
    if uploaded_file.size > settings.CSV_IMPORT_MAX_BYTES:
        raise CsvImportError("Plik jest za duży (maks. 2 MB).")
    raw = uploaded_file.read()
    for encoding in ("utf-8-sig", "cp1250"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise CsvImportError("Nie rozpoznano kodowania pliku. Zapisz go jako CSV UTF-8.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t")
    except csv.Error:
        dialect = _SemicolonDialect
    rows = list(csv.reader(io.StringIO(text), dialect))
    if not rows:
        raise CsvImportError("Plik jest pusty.")
    if len(rows) - 1 > settings.CSV_IMPORT_MAX_ROWS:
        raise CsvImportError(f"Za dużo wierszy (maks. {settings.CSV_IMPORT_MAX_ROWS}).")
    return _map_headers(rows[0]), rows[1:]


def _row_to_fields(row: list[str], mapping: dict[str, int]) -> dict:
    def cell(name):
        index = mapping.get(name)
        return row[index].strip() if index is not None and index < len(row) else ""

    day, month = parse_birthday(cell("birthday"))
    return {
        "external_id": cell("external_id").lower() if "@" in cell("external_id") else cell("external_id"),
        "first_name": cell("first_name"),
        "last_name": cell("last_name"),
        "email": cell("email").lower(),
        "position": cell("position"),
        "department": cell("department"),
        "birth_day": day,
        "birth_month": month,
        "hired_on": parse_date(cell("hired_on")),
        "is_active": True,
    }


def import_employees_csv(company, uploaded_file, *, deactivate_missing=False) -> ImportResult:
    """Upsert employees by (company, external_id). All-or-nothing.

    Re-importing the same file never creates duplicates. If any row is
    invalid nothing is written and every problem is reported with its line.
    """
    mapping, rows = _read_rows(uploaded_file)
    result = ImportResult()
    parsed: dict[str, dict] = {}

    for line_no, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        try:
            data = _row_to_fields(row, mapping)
            if data["external_id"] in parsed:
                raise ValidationError(f"powtórzony identyfikator „{data['external_id']}”")
            Employee(company=company, **data).full_clean(
                exclude=["company"], validate_unique=False, validate_constraints=False
            )
        except ValidationError as exc:
            result.errors.append(f"Wiersz {line_no}: {'; '.join(_messages(exc))}")
            continue
        parsed[data["external_id"]] = data

    if result.errors:
        return result

    with transaction.atomic():
        existing = {
            e.external_id: e
            for e in Employee.objects.for_company(company)
            .select_for_update()
            .filter(external_id__in=parsed.keys())
        }
        to_create, to_update = [], []
        for external_id, data in parsed.items():
            employee = existing.get(external_id)
            if employee is None:
                to_create.append(Employee(company=company, **data))
            else:
                for name in UPDATABLE_FIELDS:
                    setattr(employee, name, data[name])
                to_update.append(employee)
        Employee.objects.bulk_create(to_create, batch_size=500)
        Employee.objects.bulk_update(to_update, UPDATABLE_FIELDS, batch_size=500)
        result.created, result.updated = len(to_create), len(to_update)
        if deactivate_missing:
            result.deactivated = (
                Employee.objects.for_company(company)
                .filter(is_active=True)
                .exclude(external_id__in=parsed.keys())
                .update(is_active=False)
            )
    return result


def _messages(exc: ValidationError) -> list[str]:
    if hasattr(exc, "message_dict"):
        return [f"{name}: {', '.join(msgs)}" for name, msgs in exc.message_dict.items()]
    return list(exc.messages)


def matching_day_q(prefix_day: str, prefix_month: str, on: datetime.date) -> Q:
    """Q for records whose (day, month) falls on `on`.

    People born on 29 February are celebrated on 28 February in non-leap years.
    """
    q = Q(**{prefix_day: on.day, prefix_month: on.month})
    if on.month == 2 and on.day == 28 and not calendar.isleap(on.year):
        q |= Q(**{prefix_day: 29, prefix_month: 2})
    return q


def celebrating_birthday(company, on: datetime.date):
    return Employee.objects.for_company(company).filter(
        matching_day_q("birth_day", "birth_month", on), is_active=True
    )


def celebrating_anniversary(company, on: datetime.date, milestones):
    candidates = Employee.objects.for_company(company).filter(
        matching_day_q("hired_on__day", "hired_on__month", on),
        is_active=True,
        hired_on__isnull=False,
    )
    return [e for e in candidates if on.year - e.hired_on.year in milestones]


def upcoming_birthdays(company, *, start: datetime.date, days: int):
    """Employees with a birthday within [start, start+days), sorted by date."""
    dates = [start + datetime.timedelta(days=i) for i in range(days)]
    q = Q()
    for d in dates:
        q |= matching_day_q("birth_day", "birth_month", d)
    order = {(d.month, d.day): i for i, d in enumerate(dates)}
    employees = Employee.objects.for_company(company).filter(q, is_active=True)

    def sort_key(e):
        return order.get((e.birth_month, e.birth_day), order.get((2, 28), 0))

    return sorted(employees, key=sort_key)


@transaction.atomic
def delete_employee(employee: Employee) -> None:
    """GDPR erasure: remove the employee and scrub personal data from their cards."""
    from apps.cards.services import anonymize_recipients

    anonymize_recipients(employee.recipients.all())
    employee.delete()
