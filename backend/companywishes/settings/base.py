"""
Shared settings for every environment.

Secrets and anything environment-specific come from environment variables
(see `.env.example`). Nothing secret is ever committed to the repository.
"""

from pathlib import Path

import environ
from celery.schedules import crontab
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

# --- Core -------------------------------------------------------------------

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_htmx",
    "apps.core",
    "apps.companies",
    "apps.people",
    "apps.cards",
    "apps.gifts",
    "apps.fulfillment",
    "apps.billing",
    "apps.notifications",
    "apps.api",
    "apps.panel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.core.middleware.AdminAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.panel.middleware.ActiveCompanyMiddleware",
]

ROOT_URLCONF = "companywishes.urls"
WSGI_APPLICATION = "companywishes.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csp",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.panel.context_processors.panel",
            ],
        },
    },
]

# --- Database & cache ---------------------------------------------------------

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DATABASES["default"]["ATOMIC_REQUESTS"] = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("CACHE_URL", default="redis://localhost:6379/1"),
        "KEY_PREFIX": "oftionn",
    }
}

# --- Auth ---------------------------------------------------------------------

AUTH_USER_MODEL = "companies.User"
LOGIN_URL = "panel:login"
LOGIN_REDIRECT_URL = "panel:dashboard"
LOGOUT_REDIRECT_URL = "panel:login"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Brute-force protection for the HR panel login.
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 8
CSRF_COOKIE_HTTPONLY = True

# --- I18N ---------------------------------------------------------------------

LANGUAGE_CODE = "pl"
LANGUAGES = [("pl", "Polski")]
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# --- Static & media -----------------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Uploads: keep them small, logos are the only user files.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
LOGO_MAX_BYTES = 1024 * 1024
CSV_IMPORT_MAX_BYTES = 2 * 1024 * 1024
CSV_IMPORT_MAX_ROWS = 5000

# --- Security headers ---------------------------------------------------------

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

# Every company's card host (*.<BASE_DOMAIN>), served by the cards Worker.
CARD_HOSTS_SOURCE = (
    f"{env('CARD_URL_SCHEME', default='https')}://*.{env('BASE_DOMAIN', default='xn--yczenia-vwb.com.pl')}"
)

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF],
    "img-src": [
        CSP.SELF,
        "data:",
        # Template thumbnails in the HR panel are served by the cards Worker.
        CARD_HOSTS_SOURCE,
        *env.list("CSP_EXTRA_IMG_SRC", default=[]),
    ],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    # The HR panel embeds the card preview served by the Worker on the company's domain.
    "frame-src": [
        CARD_HOSTS_SOURCE,
        *env.list("CSP_EXTRA_FRAME_SRC", default=[]),
    ],
}

# Django admin is cross-tenant: 2FA + IP allowlist (empty list = no IP check).
# In production the public service runs with ADMIN_ENABLED=false (admin → 404) and
# the backoffice is served by a separate internal service reachable via Tailscale.
ADMIN_ENABLED = env.bool("ADMIN_ENABLED", default=True)
ADMIN_URL = env("DJANGO_ADMIN_URL", default="admin/")
ADMIN_ALLOWED_IPS = env.list("ADMIN_ALLOWED_IPS", default=[])
ADMIN_REQUIRE_2FA = env.bool("ADMIN_REQUIRE_2FA", default=True)

# Real client IP (see apps.core.utils.get_client_ip). Production behind Cloudflare:
# CLIENT_IP_HEADER=HTTP_CF_CONNECTING_IP. Without it, X-Forwarded-For with exactly
# TRUSTED_PROXY_COUNT trusted proxies.
CLIENT_IP_HEADER = env("CLIENT_IP_HEADER", default="")
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=0)

# --- Domain / multi-tenancy ---------------------------------------------------

BASE_DOMAIN = env("BASE_DOMAIN", default="xn--yczenia-vwb.com.pl")
PANEL_BASE_URL = env("PANEL_BASE_URL", default="https://app.xn--yczenia-vwb.com.pl")
CARD_URL_SCHEME = env("CARD_URL_SCHEME", default="https")
RESERVED_SUBDOMAINS = frozenset({"www", "app", "api", "admin", "mail", "static", "demo"})
DOMAIN_CACHE_SECONDS = 300

# Cards frontend (../cards): shared JSON Schemas and the build's template registry.
CARDS_SCHEMA_DIR = env.path("CARDS_SCHEMA_DIR", default=BASE_DIR.parent / "cards" / "schema")
CARDS_REGISTRY = env("CARDS_REGISTRY", default=str(BASE_DIR.parent / "cards" / "dist" / "registry.json"))
# Signed campaign preview for the HR panel iframe (see docs/cards-architektura.md).
CARD_PREVIEW_MAX_AGE = 10 * 60

# The Cloudflare Worker proves itself with this header; /api/* rejects anything else.
WORKER_SHARED_SECRET = env("WORKER_SHARED_SECRET")
API_REQUIRE_WORKER_SECRET = True

# Key used to derive recipient tokens. MUST NOT change once links are sent,
# otherwise every issued link stops working. Different from SECRET_KEY on purpose,
# so SECRET_KEY can be rotated independently.
TOKEN_SIGNING_KEY = env("TOKEN_SIGNING_KEY")

NINJA_NUM_PROXIES = TRUSTED_PROXY_COUNT
API_THROTTLE_RATES = {
    "read": "60/m",
    "write": "10/m",
}

# --- Business rules -----------------------------------------------------------

CARD_LINK_LIFETIME_DAYS = 365
ANNIVERSARY_MILESTONES = (1, 5, 10, 15, 20, 25, 30, 35, 40)
PREPAYMENT_MIN_RATIO = "1.00"  # 100% prepayment before links are generated
MAX_SIGNATURES_PER_RECIPIENT = 100
OCCASION_CARDS_HOUR = 7

# Retention (days), see docs/architektura.md "Retencja danych".
RETENTION_SHIPPING_ADDRESS_DAYS = 60
RETENTION_OPEN_EVENTS_DAYS = 90
RETENTION_MESSAGE_DAYS = 90

# --- E-mail -------------------------------------------------------------------

DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Życzenia <kartki@xn--yczenia-vwb.com.pl>")
SERVER_EMAIL = env("SERVER_EMAIL", default="alerts@xn--yczenia-vwb.com.pl")
MAILERS = {
    "default": {
        "BACKEND": env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend"),
        "OPTIONS": {
            "host": env("EMAIL_HOST", default="localhost"),
            "port": env.int("EMAIL_PORT", default=587),
            "username": env("EMAIL_HOST_USER", default=""),
            "password": env("EMAIL_HOST_PASSWORD", default=""),
            "use_tls": env.bool("EMAIL_USE_TLS", default=True),
            "timeout": 20,
        },
    },
}
MESSAGE_MAX_ATTEMPTS = 5

# --- External integrations ----------------------------------------------------

FULFILLMENT_BACKEND = env("FULFILLMENT_BACKEND", default="apps.fulfillment.clients.DummyFulfillmentClient")
BASELINKER_API_TOKEN = env("BASELINKER_API_TOKEN", default="")
BASELINKER_ORDER_STATUS_ID = int(env("BASELINKER_ORDER_STATUS_ID", default="") or 0)

INVOICING_BACKEND = env("INVOICING_BACKEND", default="apps.billing.clients.DummyInvoicingClient")
FAKTUROWNIA_DOMAIN = env("FAKTUROWNIA_DOMAIN", default="")
FAKTUROWNIA_API_TOKEN = env("FAKTUROWNIA_API_TOKEN", default="")
INVOICE_VAT_RATE = "23"

# --- Celery -------------------------------------------------------------------

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = None
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 5 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 4 * 60
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 60 * 60}
CELERY_BEAT_SCHEDULE = {
    "occasion-cards": {
        "task": "apps.cards.tasks.create_occasion_cards",
        "schedule": crontab(hour=OCCASION_CARDS_HOUR, minute=0),
    },
    "close-expired-selections": {
        "task": "apps.gifts.tasks.close_expired_selections",
        "schedule": crontab(hour=0, minute=15),
    },
    "dispatch-pending-messages": {
        "task": "apps.notifications.tasks.dispatch_pending_messages",
        "schedule": crontab(minute="*/5"),
    },
    "dispatch-pending-orders": {
        "task": "apps.fulfillment.tasks.dispatch_pending_orders",
        "schedule": crontab(minute="*/10"),
    },
    "sync-shipments": {
        "task": "apps.fulfillment.tasks.sync_shipments",
        "schedule": crontab(minute=20),
    },
    "apply-retention": {
        "task": "apps.core.tasks.apply_retention",
        "schedule": crontab(hour=3, minute=30),
    },
    "beat-heartbeat": {
        "task": "apps.core.tasks.heartbeat",
        "schedule": crontab(minute="*"),
    },
}

# --- Logging ------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "default"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        "django.security": {"level": "WARNING"},
    },
}
