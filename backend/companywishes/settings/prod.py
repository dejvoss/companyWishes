"""Production. Every secret comes from the environment; missing ones fail fast."""

import sentry_sdk
from django.core.exceptions import ImproperlyConfigured
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from .base import *  # noqa: F403
from .base import env

DEBUG = False

# Fail fast on missing or weak secrets instead of breaking at the first request.
for _name in ("SECRET_KEY", "TOKEN_SIGNING_KEY", "WORKER_SHARED_SECRET"):
    if len(globals().get(_name) or "") < 32:
        raise ImproperlyConfigured(f"{_name} must be set to a random value of at least 32 characters")

# Container healthchecks call http://127.0.0.1:8000/healthz directly.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "127.0.0.1", "localhost"]  # noqa: F405

# TLS ends at Cloudflare; the tunnel forwards X-Forwarded-Proto: https.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "__Host-sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken"
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=["https://app.xn--yczenia-vwb.com.pl"])

# Internal backoffice service (docker-compose "admin"): published only on the host's
# 127.0.0.1 and exposed to the tailnet with `tailscale serve` (HTTPS terminated by
# Tailscale). It never sits behind Cloudflare, so no HTTPS redirect here; the
# browser still talks HTTPS (or http://localhost), so Secure cookies keep working.
INTERNAL_ADMIN = env.bool("INTERNAL_ADMIN", default=False)
if INTERNAL_ADMIN:
    ADMIN_HOSTS = env.list("ADMIN_HOSTS", default=[])  # e.g. ofnn-wishes-server.tailnet-name.ts.net
    ADMIN_PORT = env.int("ADMIN_PORT", default=8765)
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, *ADMIN_HOSTS]
    CSRF_TRUSTED_ORIGINS = [
        *CSRF_TRUSTED_ORIGINS,
        *(f"https://{host}" for host in ADMIN_HOSTS),
        f"http://localhost:{ADMIN_PORT}",
        f"http://127.0.0.1:{ADMIN_PORT}",
    ]
    SECURE_SSL_REDIRECT = False

# Files (logos, product images) on Cloudflare R2 via the S3 API.
STORAGES["default"] = {  # noqa: F405
    "BACKEND": "storages.backends.s3.S3Storage",
    "OPTIONS": {
        "bucket_name": env("R2_BUCKET_NAME"),
        "endpoint_url": env("R2_ENDPOINT_URL"),
        "access_key": env("R2_ACCESS_KEY_ID"),
        "secret_key": env("R2_SECRET_ACCESS_KEY"),
        "custom_domain": env("R2_PUBLIC_DOMAIN", default=None),
        "region_name": "auto",
        "signature_version": "s3v4",
        "default_acl": None,
        "file_overwrite": False,
        "querystring_auth": False,
    },
}

sentry_dsn = env("SENTRY_DSN", default="")
if sentry_dsn:
    sentry_sdk.init(
        dsn=sentry_dsn,
        integrations=[DjangoIntegration(), CeleryIntegration(monitor_beat_tasks=True)],
        environment=env("SENTRY_ENVIRONMENT", default="production"),
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.05),
        send_default_pii=False,  # employee data never leaves our infrastructure
    )

ADMINS = [("Ops", env("ADMIN_EMAIL", default="alerts@xn--yczenia-vwb.com.pl"))]
