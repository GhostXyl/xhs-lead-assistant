#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${APP_ENV:-development}" != "development" || "${RESET_CONFIRM:-}" != "DELETE_DEMO_DATA" ]]; then
  echo "Use APP_ENV=development and RESET_CONFIRM=DELETE_DEMO_DATA" >&2
  exit 2
fi
database="${POSTGRES_DB:-ai_sales}"
if [[ "$database" != "ai_sales" && "$database" != *"_test" ]]; then echo "Only demo/test databases can be reset" >&2; exit 2; fi
docker compose exec -T db psql -U "${POSTGRES_USER:-ai_sales}" -d "$database" -c "TRUNCATE organizations CASCADE"
(cd backend && uv run alembic upgrade head && uv run python ../scripts/seed_demo.py)
