"""Supplier / BaseLinker adapters. Selected by settings.FULFILLMENT_BACKEND."""

import json
import logging
from dataclasses import dataclass
from functools import cache

import httpx
from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class FulfillmentError(Exception):
    """Transient: network, 5xx, rate limit. Safe to retry."""


class PermanentFulfillmentError(FulfillmentError):
    """Out of stock, invalid SKU… goes to the manual queue."""


class UnknownOutcomeError(FulfillmentError):
    """The request may or may not have been processed (e.g. read timeout).
    Never retried automatically — that could duplicate the order."""


@dataclass(frozen=True)
class ShipmentInfo:
    carrier: str
    tracking_number: str
    status: str
    delivered: bool


class DummyFulfillmentClient:
    """Development/test backend: accepts everything, ships nothing."""

    def submit_order(self, order) -> str:
        logger.info("dummy fulfillment: order %s accepted", order.external_id)
        return f"DUMMY-{order.pk}"

    def shipments(self, order) -> list[ShipmentInfo]:
        return []


class BaseLinkerClient:
    URL = "https://api.baselinker.com/connector.php"

    def __init__(self):
        if not settings.BASELINKER_API_TOKEN:
            raise RuntimeError("BASELINKER_API_TOKEN is not configured")
        self._http = httpx.Client(
            timeout=httpx.Timeout(20.0),
            headers={"X-BLToken": settings.BASELINKER_API_TOKEN},
        )

    def _call(self, method: str, parameters: dict) -> dict:
        try:
            response = self._http.post(
                self.URL, data={"method": method, "parameters": json.dumps(parameters)}
            )
            response.raise_for_status()
        except (httpx.ReadTimeout, httpx.RemoteProtocolError) as exc:
            raise UnknownOutcomeError(f"BaseLinker {method}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise FulfillmentError(f"BaseLinker {method}: {exc}") from exc
        payload = response.json()
        if payload.get("status") != "SUCCESS":
            code = payload.get("error_code", "")
            message = f"BaseLinker {method}: {code} {payload.get('error_message', '')}"
            if code in {"ERROR_STORAGE_ID", "ERROR_PRODUCT_ID", "ERROR_ORDER_PRODUCTS"}:
                raise PermanentFulfillmentError(message)
            raise FulfillmentError(message)
        return payload

    def submit_order(self, order) -> str:
        selection = order.selection
        payload = self._call(
            "addOrder",
            {
                "order_status_id": settings.BASELINKER_ORDER_STATUS_ID,
                "custom_source_id": 0,
                "date_add": int(order.created_at.timestamp()),
                "currency": "PLN",
                "payment_method": "Przedpłata (B2B)",
                "paid": True,
                "user_comments": "",
                "admin_comments": f"Życzenia {order.external_id}",
                "extra_field_1": order.external_id,
                "delivery_fullname": selection.full_name,
                "delivery_address": selection.street,
                "delivery_postcode": selection.postal_code,
                "delivery_city": selection.city,
                "delivery_country_code": "PL",
                "phone": selection.phone,
                "products": [
                    {
                        "name": order.product_name,
                        "sku": order.product_sku,
                        "price_brutto": str(order.purchase_price),
                        "tax_rate": 23,
                        "quantity": 1,
                    }
                ],
            },
        )
        return str(payload["order_id"])

    def shipments(self, order) -> list[ShipmentInfo]:
        # NOTE: verify tracking_status codes with the BaseLinker docs and the
        # chosen supplier before going live (see docs: "Wąskie gardło").
        payload = self._call("getOrderPackages", {"order_id": int(order.remote_id)})
        return [
            ShipmentInfo(
                carrier=p.get("courier_code", ""),
                tracking_number=p.get("courier_package_nr", ""),
                status=str(p.get("tracking_status", "")),
                delivered=p.get("tracking_status") == 1,
            )
            for p in payload.get("packages", [])
            if p.get("courier_package_nr")
        ]


@cache
def get_client():
    return import_string(settings.FULFILLMENT_BACKEND)()
