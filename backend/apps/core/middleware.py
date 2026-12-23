import ipaddress

from django.conf import settings
from django.http import HttpResponseNotFound

from .utils import get_client_ip


class AdminAccessMiddleware:
    """Hide the cross-tenant admin where it must not be reachable:
    - on the public service (ADMIN_ENABLED=false — the backoffice lives in the tailnet);
    - from any IP outside ADMIN_ALLOWED_IPS (when set).

    Responds 404 (not 403) so the admin's existence is not advertised.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.prefix = "/" + settings.ADMIN_URL.lstrip("/")
        self.networks = [ipaddress.ip_network(n, strict=False) for n in settings.ADMIN_ALLOWED_IPS]

    def __call__(self, request):
        if request.path.startswith(self.prefix):
            if not settings.ADMIN_ENABLED:
                return HttpResponseNotFound()
            if self.networks and not self._allowed(get_client_ip(request)):
                return HttpResponseNotFound()
        return self.get_response(request)

    def _allowed(self, ip: str) -> bool:
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return False
        return any(address in network for network in self.networks)
