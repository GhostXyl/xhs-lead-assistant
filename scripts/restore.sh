#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
backup_dir="${1:-}"
if [[ -z "$backup_dir" || ! -f "$backup_dir/database.dump" ]]; then echo "Usage: restore.sh BACKUP_DIRECTORY" >&2; exit 2; fi
if [[ "${APP_ENV:-development}" != "development" || "${RESTORE_CONFIRM:-}" != "RESTORE_AI_SALES_DEMO" ]]; then echo "Explicit development restore confirmation required" >&2; exit 2; fi
target="${RESTORE_DATABASE:-ai_sales_restore_test}"
if [[ ! "$target" =~ ^ai_sales_restore_[a-z0-9_]+$ ]]; then echo "Restore target must use ai_sales_restore_* naming" >&2; exit 2; fi
python scripts/check_backup.py "$backup_dir"
user="${POSTGRES_USER:-ai_sales}"
docker compose exec -T db dropdb -U "$user" --if-exists "$target"
docker compose exec -T db createdb -U "$user" "$target"
docker compose exec -T db pg_restore -U "$user" -d "$target" --clean --if-exists --no-owner < "$backup_dir/database.dump"
expected="$(docker compose exec -T db psql -U "$user" -d "${POSTGRES_DB:-ai_sales}" -t -A -c "SELECT (SELECT count(*) FROM companies), (SELECT count(*) FROM evidence_items), (SELECT version_num FROM alembic_version)")"
actual="$(docker compose exec -T db psql -U "$user" -d "$target" -t -A -c "SELECT (SELECT count(*) FROM companies), (SELECT count(*) FROM evidence_items), (SELECT version_num FROM alembic_version)")"
if [[ "$expected" != "$actual" ]]; then echo "Restore integrity mismatch" >&2; exit 1; fi
restore_root="var/restore_test"
mkdir -p "$restore_root"
tar -xf "$backup_dir/evidence.tar" -C "$restore_root"
restore_url="$(cd backend && RESTORE_DATABASE="$target" uv run python -c 'import os; from sqlalchemy.engine import make_url; from app.config import get_settings; print(make_url(get_settings().database_url).set(database=os.environ["RESTORE_DATABASE"]).render_as_string(hide_password=False))')"
(cd backend && DATABASE_URL="$restore_url" uv run python -c 'from app.db import SessionLocal; from app.services.maintenance.retention import cleanup_expired_records; db=SessionLocal(); cleanup_expired_records(db); db.commit(); db.close()')
printf 'Restore verified: database=%s counts_and_migration=%s\n' "$target" "$actual"
