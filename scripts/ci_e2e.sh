#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p var/log
pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT INT TERM

(cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000) >var/log/ci-api.log 2>&1 & pids+=("$!")
(cd backend && uv run python -m app.workers.worker) >var/log/ci-worker.log 2>&1 & pids+=("$!")
(cd backend && uv run python -m app.workers.scheduler) >var/log/ci-dispatcher.log 2>&1 & pids+=("$!")
(cd frontend && npm run dev -- --host 127.0.0.1) >var/log/ci-frontend.log 2>&1 & pids+=("$!")

uv run --python 3.12 --no-project python -c 'import time,urllib.request
urls=["http://127.0.0.1:8000/health/ready","http://127.0.0.1:5173/login"]
for url in urls:
 for _ in range(60):
  try:
   with urllib.request.urlopen(url,timeout=2) as response:
    if response.status==200: break
  except OSError: time.sleep(1)
 else: raise SystemExit(f"service not ready: {url}")'

cd frontend
set -o pipefail
npm run test:e2e 2>&1 | tee ../var/e2e.log
