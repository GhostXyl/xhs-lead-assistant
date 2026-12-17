import os
import subprocess
import sys
from pathlib import Path

import psycopg
from sqlalchemy.engine import make_url

from app.config import get_settings


ROOT = Path(__file__).resolve().parents[1]
url = os.getenv("TEST_DATABASE_URL") or str(make_url(get_settings().database_url).set(database="ai_sales_test"))
if not url.startswith("sqlite") and "test" not in make_url(url).database:
    raise SystemExit("Tests require a dedicated test database")
if not url.startswith("sqlite"):
    test_url = make_url(url)
    admin_url = test_url.set(database="postgres").render_as_string(hide_password=False).replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(admin_url, autocommit=True) as connection:
        exists = connection.execute("SELECT 1 FROM pg_database WHERE datname=%s", (test_url.database,)).fetchone()
        if not exists:
            connection.execute(f'CREATE DATABASE "{test_url.database}"')
environment = os.environ.copy()
environment["TEST_DATABASE_URL"] = url
result = subprocess.run([sys.executable, "-m", "pytest"], cwd=ROOT / "backend", env=environment, check=False)
raise SystemExit(result.returncode)
