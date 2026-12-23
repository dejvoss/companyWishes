#!/usr/bin/env bash
# Daily pg_dump to Cloudflare R2 (cron on the server VM). Restore is tested monthly:
#   gunzip -c dump.sql.gz | docker compose exec -T postgres psql -U "$POSTGRES_USER" "$POSTGRES_DB"
set -euo pipefail
cd "$(dirname "$0")/.."
source .env
source deploy/compose.sh
stamp=$(date -u +%Y-%m-%dT%H%M%SZ)
file="/tmp/ofnn-wishes-${stamp}.sql.gz"
$COMPOSE exec -T postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "$file"
AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY" \
  aws s3 cp "$file" "s3://${R2_BACKUP_BUCKET}/postgres/${stamp}.sql.gz" --endpoint-url "$R2_ENDPOINT_URL"
rm -f "$file"
