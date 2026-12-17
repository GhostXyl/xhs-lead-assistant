#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${APP_ENV:-development}" != "development" ]]; then echo "Backup is limited to development in this script" >&2; exit 2; fi
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="var/backups/$stamp"
mkdir -p "$target"
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-ai_sales}" -d "${POSTGRES_DB:-ai_sales}" --format=custom > "$target/database.dump"
if [[ -d var/evidence || -d var/imports ]]; then tar -cf "$target/evidence.tar" --ignore-failed-read var/evidence var/imports; else tar -cf "$target/evidence.tar" --files-from /dev/null; fi
cp .env.example "$target/env.example"
(cd backend && uv run alembic current) > "$target/migration.txt"
python scripts/check_backup.py "$target" --write-manifest
printf '%s\n' "$target" > var/backups/latest
printf 'Backup created at %s\n' "$target"
