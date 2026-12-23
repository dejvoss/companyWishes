#!/usr/bin/env bash
# Deploy the backend stack (server or laptop). Run from the repository checkout:
#   backend/deploy/deploy.sh [git-ref]      server: fetch and check out the ref (default: origin/main)
#   backend/deploy/deploy.sh current        laptop: deploy the working tree as it is, git untouched
#
# Steps: fetch → build image → migrate (separate step, never at container start)
# → restart services → import card templates → health checks.
set -euo pipefail

REF="${1:-origin/main}"
cd "$(dirname "$0")/.."              # backend/
source deploy/compose.sh             # $COMPOSE: "docker compose" or "docker-compose"

test -f .env || { echo "backend/.env is missing (copy .env.example and fill in secrets)"; exit 1; }
test -f tunnel.env || { echo "backend/tunnel.env is missing (TUNNEL_TOKEN of this environment's Cloudflare Tunnel)"; exit 1; }

if [ "$REF" = "current" ]; then
  echo "==> Deploying the current working tree: $(git log -1 --oneline 2>/dev/null || echo 'no git')"
else
  echo "==> Fetching $REF"
  git fetch --quiet origin
  git checkout --quiet --detach "$REF"
  echo "    $(git log -1 --oneline)"
fi

echo "==> Building image"
$COMPOSE build web

echo "==> Migrating database"
$COMPOSE up -d postgres redis
$COMPOSE run --rm web python manage.py migrate --noinput
$COMPOSE run --rm web python manage.py check --deploy --fail-level WARNING

echo "==> Restarting services"
$COMPOSE up -d --remove-orphans

echo "==> Importing card templates"
if ! $COMPOSE run --rm web python manage.py sync_templates; then
  # Not fatal: on the very first deploy the cards Worker (CARDS_REGISTRY) may not be live yet.
  echo "    WARNING: card templates were not imported (is the cards Worker deployed? see CARDS_REGISTRY)."
  echo "    Run later: cd $(pwd) && $COMPOSE run --rm web python manage.py sync_templates"
fi

echo "==> Health checks"
for service in web admin; do
  for i in $(seq 1 30); do
    if $COMPOSE exec -T "$service" python -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status != 200)"; then
      echo "    $service: ok"; break
    fi
    [ "$i" = 30 ] && { echo "    $service: FAILED"; exit 1; }
    sleep 2
  done
done
$COMPOSE ps
echo "==> Done. Celery beat health (heartbeat) is checked by the beat container every 5 minutes."
