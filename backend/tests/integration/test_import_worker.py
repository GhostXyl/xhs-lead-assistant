import os
import subprocess
import sys
from pathlib import Path

import pytest
import redis

from app.models import BackgroundJob, Company, ImportBatch, OutboxEvent, RawRecord
from app.services.imports.service import create_import_batch
from app.services.jobs.service import dispatch_outbox_once, enqueue_background_job
from tests.conftest import DATABASE_URL, IS_SQLITE, TestingSessionLocal

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
pytestmark = pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Real RQ worker runs in Linux CI")
MAPPING = {
    "source_record_id": "source_record_id",
    "legal_name": "legal_name",
    "country_code": "country_code",
    "region": "region",
    "qualification": "qualification",
    "序号": "source_record_id",
    "企业名称": "legal_name",
    "所在区": "region",
    "名单批次": "qualification",
}


def test_real_worker_imports_each_file_twice(db, admin_user, source, tmp_path, monkeypatch):
    redis_url = "redis://localhost:6379/15"
    redis_client = redis.Redis.from_url(redis_url)
    redis_client.flushdb()
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "import_storage_path", tmp_path)
    batches = []
    for cycle in range(2):
        for filename in ("demo_companies.csv", "demo_companies.xlsx", "demo_announcement.docx"):
            batch = create_import_batch(
                db,
                source.id,
                filename,
                (FIXTURES / filename).read_bytes(),
                admin_user.id,
            )
            batch.mapping = MAPPING
            batch.status = "mapped"
            enqueue_background_job(
                db,
                "import",
                f"import:{batch.id}:{cycle}",
                {"batch_id": str(batch.id)},
                "imports",
                org_id=source.org_id,
            )
            batches.append(batch)
            db.commit()

    published = dispatch_outbox_once(
        session_factory=TestingSessionLocal,
        redis_url=redis_url,
        queue_prefix="test_",
    )
    assert published == 6
    environment = os.environ.copy()
    environment.update(
        {
            "DATABASE_URL": DATABASE_URL,
            "REDIS_URL": redis_url,
            "QUEUE_PREFIX": "test_",
            "IMPORT_STORAGE_PATH": str(tmp_path),
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "app.workers.worker", "--burst"],
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr

    db.expire_all()
    for batch in batches:
        stored = db.get(ImportBatch, batch.id)
        assert stored.status == "completed"
        assert db.query(RawRecord).filter_by(batch_id=batch.id).count() > 0
    assert db.query(BackgroundJob).filter_by(status="completed").count() == 6
    assert db.query(OutboxEvent).filter_by(status="published").count() == 6
    company_names = db.query(Company.legal_name).all()
    direct_names = db.connection().exec_driver_sql("SELECT legal_name FROM companies").all()
    batch_counts = [
        (stored.original_filename, stored.counts.get("companies_created"), stored.counts.get("companies_linked"))
        for stored in db.query(ImportBatch).order_by(ImportBatch.created_at).all()
    ]
    assert db.query(Company).count() == 7, {
        "company_names": company_names,
        "direct_names": direct_names,
        "batch_counts": batch_counts,
    }
    redis_client.flushdb()
