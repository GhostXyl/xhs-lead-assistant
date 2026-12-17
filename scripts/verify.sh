#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose config --quiet
python scripts/check_no_secrets.py .
make migrate
make test
(cd backend && uv run --extra dev ruff check app tests migrations)
(cd frontend && npm audit)
bash scripts/ci_e2e.sh
make capacity
make backup
RESTORE_CONFIRM=RESTORE_AI_SALES_DEMO RESTORE_DATABASE=ai_sales_restore_test bash scripts/restore.sh "$(cat var/backups/latest)"
printf 'AI Sales verification completed successfully.\n'
