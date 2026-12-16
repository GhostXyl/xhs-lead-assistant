import pytest
from alembic import command
from sqlalchemy import inspect

from tests.conftest import IS_SQLITE, alembic_config, engine

pytestmark = pytest.mark.skipif(IS_SQLITE, reason="PostgreSQL migration contract runs in Linux CI")


def test_empty_database_upgrade_downgrade_upgrade():
    config = alembic_config()
    command.upgrade(config, "head")
    assert inspect(engine).has_table("users")
    assert inspect(engine).has_table("audit_logs")

    command.downgrade(config, "base")
    assert not inspect(engine).has_table("users")

    command.upgrade(config, "head")
    assert inspect(engine).has_table("users")
    assert inspect(engine).has_table("data_sources")


def test_postgresql_trgm_extension_is_available():
    if IS_SQLITE:
        return
    with engine.connect() as connection:
        result = connection.exec_driver_sql("SELECT COUNT(*) FROM pg_extension WHERE extname = 'pg_trgm'")
    assert result.scalar_one() == 1
