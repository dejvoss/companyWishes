# syntax=docker/dockerfile:1.7

# --- Build: resolve dependencies with uv into a venv -------------------------------
FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

# --- Runtime: minimal image, non-root user ----------------------------------------
FROM python:3.14-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=companywishes.settings.prod
RUN groupadd --system app && useradd --system --gid app --home /app app
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --chown=app:app backend/ .
# Shared API contract / manifest schemas (settings.CARDS_SCHEMA_DIR = /cards/schema).
COPY --chown=app:app cards/schema /cards/schema
# collectstatic needs settings to import; these build-only placeholders are never used at runtime.
RUN DJANGO_SECRET_KEY=build-only-placeholder-never-used-at-runtime \
    TOKEN_SIGNING_KEY=build-only-placeholder-never-used-at-runtime \
    WORKER_SHARED_SECRET=build-only-placeholder-never-used-at-runtime \
    DATABASE_URL=sqlite:////tmp/build.db R2_BUCKET_NAME=x R2_ENDPOINT_URL=http://x \
    R2_ACCESS_KEY_ID=x R2_SECRET_ACCESS_KEY=x \
    python manage.py collectstatic --noinput
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status != 200)"
CMD ["gunicorn", "companywishes.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-", "--forwarded-allow-ips", "*"]
