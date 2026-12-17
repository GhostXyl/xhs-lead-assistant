.PHONY: setup infra migrate seed-demo dev demo test e2e verify backup restore reset-demo capacity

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
	cd backend && uv run python ../scripts/run_tests.py
	cd frontend && npm run build

e2e:
	cd frontend && npm run test:e2e

verify:
	bash scripts/verify.sh

backup:
	bash scripts/backup.sh

restore:
	@test -n "$(BACKUP_DIR)" || { echo "Usage: make restore BACKUP_DIR=var/backups/<timestamp>"; exit 2; }
	bash scripts/restore.sh "$(BACKUP_DIR)"

reset-demo:
	bash scripts/reset_demo.sh

capacity:
	bash scripts/capacity.sh
