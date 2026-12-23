#!/usr/bin/env bash
# Prepare a SHARED Docker host (the Proxmox VM that replaces Hetzner and runs other
# apps too) for the Życzenia stack. Run as root on that host:
#
#   sudo bash prepare-host.sh [app-dir] [deploy-user]
#     app-dir      checkout directory   (default /srv/companyWishes)
#     deploy-user  user running deploys (default deploy)
#
# Deliberately non-invasive: it does NOT install or upgrade packages, touch the
# firewall, Docker's daemon config or the timezone — those belong to the host,
# not to one app. It only checks the prerequisites and creates what this app needs.
set -euo pipefail

APP_DIR="${1:-/srv/companyWishes}"
DEPLOY_USER="${2:-deploy}"
ADMIN_PORT="${ADMIN_PORT:-8765}"
problems=0

[ "$(id -u)" -eq 0 ] || { echo "Run as root (sudo)."; exit 1; }

ok() { echo "  ok    $*"; }
bad() { echo "  FAIL  $*"; problems=$((problems + 1)); }
warn() { echo "  warn  $*"; }

echo "==> Prerequisites"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  ok "Docker $(docker version --format '{{.Server.Version}}')"
else
  bad "Docker is not installed or not running"
fi

compose=""
if docker compose version >/dev/null 2>&1; then
  compose="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  compose="docker-compose"
fi
if [ -n "$compose" ]; then
  major=$($compose version --short 2>/dev/null | sed 's/^v//' | cut -d. -f1)
  if [ "${major:-0}" -ge 2 ]; then ok "Compose $($compose version --short) ($compose)"
  else bad "Compose v2+ required, found $($compose version --short 2>/dev/null)"; fi
else
  bad "Docker Compose not found (plugin 'docker compose' or 'docker-compose' v2)"
fi

# The image uses BuildKit cache mounts.
if docker buildx version >/dev/null 2>&1; then ok "buildx $(docker buildx version | awk '{print $2}')"
else bad "docker buildx missing (Debian: apt install docker-buildx  |  Docker repo: docker-buildx-plugin)"; fi

command -v git >/dev/null 2>&1 && ok "git" || bad "git missing"

# Other apps on this host must not already use the backoffice port (127.0.0.1:$ADMIN_PORT).
if ss -ltnH "( sport = :$ADMIN_PORT )" 2>/dev/null | grep -q .; then
  bad "port $ADMIN_PORT is in use — set another ADMIN_PORT in backend/.env (and use it for tailscale serve / SSH tunnel)"
else
  ok "port $ADMIN_PORT free (backoffice, 127.0.0.1 only)"
fi

# Names this stack creates; a clash means another app already uses them.
for name in ofnn-wishes_postgres_data ofnn-wishes_redis_data; do
  docker volume inspect "$name" >/dev/null 2>&1 && warn "volume $name already exists (re-run, or another app?)"
done

if [ -f /etc/docker/daemon.json ] && grep -q '"max-size"' /etc/docker/daemon.json; then
  ok "Docker log rotation configured"
else
  warn "no Docker log rotation in /etc/docker/daemon.json — container logs can fill the disk (host-wide setting, your call)"
fi

echo "==> App user and directory"
if id "$DEPLOY_USER" >/dev/null 2>&1; then
  ok "user $DEPLOY_USER exists"
else
  adduser --disabled-password --gecos "" "$DEPLOY_USER"
  ok "user $DEPLOY_USER created"
fi
if id -nG "$DEPLOY_USER" | tr ' ' '\n' | grep -qx docker; then
  ok "$DEPLOY_USER in group docker"
else
  usermod -aG docker "$DEPLOY_USER"
  ok "$DEPLOY_USER added to group docker"
fi
install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "/home/$DEPLOY_USER/.ssh"
if [ -e "$APP_DIR" ] && [ -n "$(ls -A "$APP_DIR" 2>/dev/null)" ]; then
  ok "$APP_DIR exists (not touched)"
else
  install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$APP_DIR"
  ok "$APP_DIR created, owned by $DEPLOY_USER"
fi

echo
if [ "$problems" -gt 0 ]; then
  echo "$problems problem(s) above — fix them before deploying."
  exit 1
fi
echo "Host ready. Next (as $DEPLOY_USER): docs/deploy.md section 4 — clone into $APP_DIR, .env, tunnel.env, deploy.sh."
