"""Invoicing adapters. Fakturownia forwards B2B invoices to KSeF."""

import logging
from dataclasses import dataclass
from functools import cache

import httpx
from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class InvoicingError(Exception):
    pass


@dataclass(frozen=True)
class IssuedInvoice:
    remote_id: str
    number: str


class DummyInvoicingClient:
    def issue(self, invoice) -> IssuedInvoice:
        logger.info("dummy invoicing: %s", invoice.external_id)
        return IssuedInvoice(remote_id=f"DUMMY-{invoice.pk}", number=f"FV/TEST/{invoice.pk}")


class FakturowniaClient:
    def __init__(self):
        if not (settings.FAKTUROWNIA_DOMAIN and settings.FAKTUROWNIA_API_TOKEN):
            raise RuntimeError("Fakturownia is not configured")
        self._base = f"https://{settings.FAKTUROWNIA_DOMAIN}.fakturownia.pl"
        self._http = httpx.Client(timeout=httpx.Timeout(30.0))

    def issue(self, invoice) -> IssuedInvoice:
        company = invoice.company
        body = {
            "api_token": settings.FAKTUROWNIA_API_TOKEN,
            "invoice": {
                "kind": "advance",
                "oid": invoice.external_id,  # our idempotency key
                "buyer_name": company.name,
                "buyer_tax_no": company.tax_id,
                "buyer_email": company.billing_email,
                "positions": [
                    {
                        "name": invoice.description,
                        "quantity": invoice.quantity,
                        "total_price_gross": str(invoice.total_gross),
                        "tax": str(invoice.vat_rate.normalize()),
                    }
                ],
            },
        }
        try:
            response = self._http.post(f"{self._base}/invoices.json", json=body)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise InvoicingError(str(exc)) from exc
        data = response.json()
        return IssuedInvoice(remote_id=str(data["id"]), number=data.get("number", ""))


@cache
def get_client():
    return import_string(settings.INVOICING_BACKEND)()
