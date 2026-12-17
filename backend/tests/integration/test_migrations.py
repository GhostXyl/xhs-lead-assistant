from datetime import timedelta

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.models import ImportBatch, RawRecord, RightsRequest, utc_now
from tests.conftest import IS_SQLITE, alembic_config, engine
from tests.integration import test_eligibility

pytestmark = pytest.mark.skipif(IS_SQLITE, reason="PostgreSQL migration contract runs in Linux CI")


@pytest.fixture
def eligibility_context(db, admin_user, source, organization):
    return test_eligibility.eligibility_context.__wrapped__(db, admin_user, source, organization)


def test_legacy_rights_and_raw_link_data_upgrade_and_downgrade(db, admin_user, source, eligibility_context):
    point = eligibility_context["point"]
    batch = ImportBatch(
        org_id=source.org_id,
        source_id=source.id,
        created_by=admin_user.id,
        original_filename="legacy.csv",
        storage_path="legacy.csv",
        media_type="text/csv",
        file_sha256="f" * 64,
        mapping={},
        counts={},
        errors=[],
    )
    db.add(batch)
    db.flush()
    raw = RawRecord(
        batch_id=batch.id,
        source_record_key="legacy-row",
        payload={"contact_email": "public@example.invalid"},
        payload_sha256="a" * 64,
        location={"row": 2},
    )
    request = RightsRequest(
        org_id=admin_user.org_id,
        subject_key=point.value_hash,
        contact_ciphertext=point.value_ciphertext,
        request_type="withdrawal",
        status="processing",
        due_at=utc_now() + timedelta(days=30),
        verified_by=admin_user.id,
        verified_at=utc_now(),
    )
    db.add_all([raw, request])
    db.commit()
    point_id = point.id
    raw_id = raw.id
    request_id = request.id
    db.close()
    config = alembic_config()

    command.downgrade(config, "0008_rights_execution")
    command.upgrade(config, "0009_rights_verification_cleanup")
    with engine.connect() as connection:
        legacy = connection.execute(
            text("SELECT status, verified_by, verified_at, verification_evidence FROM rights_requests WHERE id = :id"),
            {"id": request_id},
        ).one()
        assert legacy.status == "verifying"
        assert legacy.verified_by is None
        assert legacy.verified_at is None
        assert legacy.verification_evidence is None
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE contact_points SET raw_record_id = :raw_id WHERE id = :point_id"),
            {"raw_id": raw_id, "point_id": point_id},
        )

    command.upgrade(config, "head")
    with engine.connect() as connection:
        linked_raw_id = connection.execute(
            text("SELECT raw_record_id FROM contact_point_raw_records WHERE contact_point_id = :point_id"),
            {"point_id": point_id},
        ).scalar_one()
        assert linked_raw_id == raw_id

    command.downgrade(config, "0009_rights_verification_cleanup")
    assert not inspect(engine).has_table("contact_point_raw_records")
    command.upgrade(config, "head")
    assert inspect(engine).has_table("contact_point_raw_records")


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
