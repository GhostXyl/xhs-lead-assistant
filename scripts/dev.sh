#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p var/log
pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT INT TERM

(cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000) >var/log/api.log 2>&1 & pids+=("$!")
(cd backend && uv run python -m app.workers.worker) >var/log/worker.log 2>&1 & pids+=("$!")
(cd backend && uv run python -m app.workers.scheduler) >var/log/dispatcher.log 2>&1 & pids+=("$!")
(cd frontend && npm run dev -- --host 127.0.0.1) >var/log/frontend.log 2>&1 & pids+=("$!")
wait -n "${pids[@]}"
