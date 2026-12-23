#!/usr/bin/env bash
# Monthly backup restore test (docs/architektura.md: "comiesięczny test odtworzenia").
# Restores the newest dump from R2 into a throwaway Postgres container and checks it.
set -euo pipefail
cd "$(dirname "$0")/.."
source .env

work=$(mktemp -d)
trap 'docker rm -f ofnn-wishes-restore-test >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

latest=$(AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY" \
  aws s3 ls "s3://${R2_BACKUP_BUCKET}/postgres/" --endpoint-url "$R2_ENDPOINT_URL" | sort | tail -1 | awk '{print $4}')
[ -n "$latest" ] || { echo "No backups found"; exit 1; }
echo "==> Restoring $latest"
AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY" \
  aws s3 cp "s3://${R2_BACKUP_BUCKET}/postgres/$latest" "$work/dump.sql.gz" --endpoint-url "$R2_ENDPOINT_URL" --only-show-errors

docker run -d --name ofnn-wishes-restore-test -e POSTGRES_PASSWORD=restore -e POSTGRES_DB=restore postgres:17 >/dev/null
until docker exec ofnn-wishes-restore-test pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
gunzip -c "$work/dump.sql.gz" | docker exec -i ofnn-wishes-restore-test psql -q -U postgres -d restore -v ON_ERROR_STOP=1 >/dev/null

companies=$(docker exec ofnn-wishes-restore-test psql -tA -U postgres -d restore -c "select count(*) from companies_company")
migrations=$(docker exec ofnn-wishes-restore-test psql -tA -U postgres -d restore -c "select count(*) from django_migrations")
echo "==> OK: $companies companies, $migrations migrations applied in the restored copy"
