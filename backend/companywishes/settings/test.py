"""Test settings: fast, isolated, deterministic."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-secret-key")
os.environ.setdefault("TOKEN_SIGNING_KEY", "test-token-key")
os.environ.setdefault("WORKER_SHARED_SECRET", "test-worker-secret")
os.environ.setdefault("DATABASE_URL", "sqlite://:memory:")

from .base import *  # noqa: E402, F403

DEBUG = False
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
STORAGES["staticfiles"] = {  # noqa: F405
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
}
BASE_DOMAIN = "example.test"
ADMIN_REQUIRE_2FA = False
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
FULFILLMENT_BACKEND = "apps.fulfillment.clients.DummyFulfillmentClient"
INVOICING_BACKEND = "apps.billing.clients.DummyInvoicingClient"
