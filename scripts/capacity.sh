#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
capacity_url="$(cd backend && uv run python -c 'from sqlalchemy.engine import make_url; from app.config import get_settings; print(make_url(get_settings().database_url).set(database="ai_sales_capacity_test").render_as_string(hide_password=False))')"
docker compose exec -T db dropdb -U "${POSTGRES_USER:-ai_sales}" --if-exists ai_sales_capacity_test
docker compose exec -T db createdb -U "${POSTGRES_USER:-ai_sales}" ai_sales_capacity_test
(cd backend && DATABASE_URL="$capacity_url" uv run alembic upgrade head && DATABASE_URL="$capacity_url" uv run python ../scripts/capacity_check.py)
