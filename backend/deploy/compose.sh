# Sourced by the deploy scripts: sets $COMPOSE to "docker compose" (plugin) or
# "docker-compose" (standalone binary). Compose v2+ is required — v1 (Python,
# end-of-life) does not understand this compose file.
if docker compose version >/dev/null 2>&1; then
  COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE="docker-compose"
else
  echo "Docker Compose not found (install the compose plugin or the docker-compose v2 binary)" >&2
  exit 1
fi
major=$($COMPOSE version --short 2>/dev/null | sed 's/^v//' | cut -d. -f1)
if [ -z "$major" ] || [ "$major" -lt 2 ]; then
  echo "Docker Compose v2+ required, found: $($COMPOSE version 2>/dev/null | head -1)" >&2
  exit 1
fi
