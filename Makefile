.PHONY: setup infra migrate seed-demo dev demo test e2e verify backup restore reset-demo

setup:
	bash scripts/bootstrap.sh

infra:
	docker compose up -d --wait
	uv run --python 3.12 scripts/wait_for_services.py

migrate:
	cd backend && uv run alembic upgrade head

seed-demo:
	cd backend && uv run python ../scripts/seed_demo.py

dev:
	bash scripts/dev.sh

demo:
	cd backend && uv run python ../scripts/demo_flow.py

test:
	cd backend && uv run --extra dev pytest
	cd frontend && npm run build

e2e:
	cd frontend && npm run test:e2e

verify:
	bash scripts/verify.sh

backup:
	bash scripts/backup.sh

restore:
	bash scripts/restore.sh

reset-demo:
	bash scripts/reset_demo.sh
