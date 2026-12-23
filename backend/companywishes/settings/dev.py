"""Local development. Never use in production."""

import os

# Non-secret placeholders so `manage.py runserver` works out of the box.
# Real values belong in `.env` (see `.env.example`).
os.environ.setdefault("DJANGO_SECRET_KEY", "dev-only-insecure-secret-key-change-me")
os.environ.setdefault("TOKEN_SIGNING_KEY", "dev-only-insecure-token-key")
os.environ.setdefault("WORKER_SHARED_SECRET", "dev-only-worker-secret")
os.environ.setdefault("DATABASE_URL", "sqlite:///db.sqlite3")

from .base import *  # noqa: E402, F403
from .base import BASE_DIR, env  # noqa: E402

DEBUG = True
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[".localhost", "127.0.0.1"])

DATABASES["default"].setdefault("NAME", str(BASE_DIR / "db.sqlite3"))  # noqa: F405

if not env("CACHE_URL", default=""):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

ADMIN_REQUIRE_2FA = env.bool("ADMIN_REQUIRE_2FA", default=False)
# Cards are served by `wrangler dev` (cards/) on :8787; *.localhost resolves to loopback,
# so http://{company}.localhost:8787/w/{token} works per tenant.
CARD_URL_SCHEME = "http"
BASE_DOMAIN = env("BASE_DOMAIN", default="localhost:8787")
SECURE_CSP["frame-src"] = [f"http://*.{BASE_DOMAIN}"]  # noqa: F405
SECURE_CSP["img-src"] = [*SECURE_CSP["img-src"][:2], f"http://*.{BASE_DOMAIN}"]  # noqa: F405
PANEL_BASE_URL = env("PANEL_BASE_URL", default="http://localhost:8000")

STORAGES["staticfiles"] = {  # noqa: F405
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
}

# Without a Redis broker, run tasks inline so the whole flow works locally.
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=True)
CELERY_TASK_EAGER_PROPAGATES = True
