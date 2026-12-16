#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
command -v uv >/dev/null
command -v node >/dev/null
command -v npm >/dev/null
uv python find 3.12 >/dev/null
node -e 'const major=Number(process.versions.node.split(".")[0]); if (major < 20) process.exit(1)'
uv run --python 3.12 --no-project python scripts/create_local_env.py
cd backend
uv sync --extra dev
cd ../frontend
npm ci
cd ..
uv run --python 3.12 --no-project python scripts/check_no_secrets.py .
