import csv

from django.conf import settings
from django.http import HttpResponse

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def get_client_ip(request) -> str:
    """Visitor IP for rate limits, login lockout and the admin allowlist.

    Behind Cloudflare set CLIENT_IP_HEADER=HTTP_CF_CONNECTING_IP: Cloudflare
    overwrites that header, and the app is reachable only through the Cloudflare
    Tunnel (no published ports), so it cannot be spoofed. Otherwise trust exactly TRUSTED_PROXY_COUNT proxies
    in X-Forwarded-For.
    """
    header = settings.CLIENT_IP_HEADER
    if header and request.META.get(header):
        return request.META[header].strip()
    proxies = settings.TRUSTED_PROXY_COUNT
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if proxies and forwarded:
        addrs = [a.strip() for a in forwarded.split(",")]
        return addrs[-min(proxies, len(addrs))]
    return request.META.get("REMOTE_ADDR", "")


def csv_safe(value) -> str:
    """Neutralise spreadsheet formula injection in exported cells."""
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


def csv_response(filename: str, header: list[str], rows) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("﻿")  # BOM so Excel detects UTF-8 (Polish characters)
    writer = csv.writer(response, delimiter=";")
    writer.writerow(header)
    for row in rows:
        writer.writerow([csv_safe(cell) for cell in row])
    return response
