from django.conf import settings
from django.utils.crypto import constant_time_compare
from ninja.errors import HttpError
from ninja.throttling import SimpleRateThrottle

from apps.companies.services import resolve_domain
from apps.core.utils import get_client_ip

WORKER_SECRET_HEADER = "X-Worker-Secret"  # noqa: S105 — header name, not a secret


class WorkerAuth:
    """Only the Cloudflare Worker may call the API: it proves itself with a shared
    secret. Without the secret the forwarded host could be spoofed, so 401."""

    def __call__(self, request):
        if not settings.API_REQUIRE_WORKER_SECRET:
            return True
        provided = request.headers.get(WORKER_SECRET_HEADER, "")
        return bool(provided) and constant_time_compare(provided, settings.WORKER_SHARED_SECRET)


def request_company(request):
    """Tenant from the visitor's original host (X-Forwarded-Host set by the Worker).

    Unknown or inactive domain → 404, same as a bad token (docs: "Odpowiedzi awaryjne").
    """
    host = request.headers.get("X-Forwarded-Host") or (
        "" if settings.API_REQUIRE_WORKER_SECRET else request.get_host()
    )
    domain = resolve_domain(host)
    if domain is None:
        raise HttpError(404, "Nie znaleziono kartki.")
    return domain.company


class IPRateThrottle(SimpleRateThrottle):
    """Per-client-IP limit, applied to every public call (authenticated or not:
    here `auth` is the Worker, not the visitor)."""

    def __init__(self, scope: str):
        self.scope = scope
        super().__init__(settings.API_THROTTLE_RATES[scope])

    def get_cache_key(self, request):
        return self.cache_format % {"scope": self.scope, "ident": visitor_ip(request)}


def visitor_ip(request) -> str:
    """The card visitor's IP. API calls arrive from the Worker (its own egress IP),
    so the Worker forwards the visitor's address in X-Client-IP. The header is
    trusted only once the Worker secret was verified (auth runs before throttling)."""
    if request.auth is True and settings.API_REQUIRE_WORKER_SECRET:
        forwarded = request.headers.get("X-Client-IP", "").strip()
        if forwarded:
            return forwarded
    return get_client_ip(request)
