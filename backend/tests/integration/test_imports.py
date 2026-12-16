from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from app.config import get_settings
from app.models import Company, EvidenceItem, ImportBatch, RawRecord
from app.services.imports.service import execute_import
from app.workers.jobs import execute_job
from tests.conftest import TestingSessionLocal, csrf_headers, login

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"
MAPPING = {
    "source_record_id": "source_record_id",
    "legal_name": "legal_name",
    "country_code": "country_code",
    "region": "region",
    "qualification": "qualification",
    "website": "website",
    "contact_name": "contact_name",
    "contact_email": "contact_email",
}


def upload_csv(client, source):
    with (FIXTURES / "demo_companies.csv").open("rb") as file:
        return client.post(
            "/api/v1/imports",
            data={"source_id": str(source.id)},
            files={"file": ("demo_companies.csv", file, "text/csv")},
            headers=csrf_headers(client),
        )


def test_upload_preview_mapping_and_idempotent_import(client, admin_user, source, db, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "import_storage_path", tmp_path)
    login(client)
    uploaded = upload_csv(client, source)

    assert uploaded.status_code == 201, uploaded.text
    batch = uploaded.json()
    assert len(batch["file_sha256"]) == 64

    preview = client.get(f"/api/v1/imports/{batch['id']}/preview")
    assert preview.status_code == 200
    assert "legal_name" in preview.json()["headers"]
    assert "prospect@example.invalid" not in str(preview.json()["rows"])

    mapped = client.put(
        f"/api/v1/imports/{batch['id']}/mapping",
        json={"version": batch["version"], "mapping": MAPPING},
        headers=csrf_headers(client),
    )
    assert mapped.status_code == 200, mapped.text

    started = client.post(
        f"/api/v1/imports/{batch['id']}/start",
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-import-001"},
    )
    assert started.status_code == 202, started.text
    execute_job(started.json()["job_id"], session_factory=TestingSessionLocal)

    db.expire_all()
    stored = db.get(ImportBatch, UUID(batch["id"]))
    assert stored.status == "completed"
    assert stored.counts["created"] == 4
    assert db.scalar(select(func.count(RawRecord.id)).where(RawRecord.batch_id == stored.id)) == 4
    assert db.scalar(select(func.count(EvidenceItem.id)).where(EvidenceItem.source_id == source.id)) == 4
    assert db.query(Company).count() == 3

    execute_import(stored.id, session_factory=TestingSessionLocal)
    db.expire_all()
    assert db.scalar(select(func.count(RawRecord.id)).where(RawRecord.batch_id == stored.id)) == 4

    report = client.get(f"/api/v1/imports/{batch['id']}")
    assert report.status_code == 200
    assert report.json()["status"] == "completed"
    assert report.json()["counts"]["created"] == 4


def test_repeated_start_uses_same_job(client, admin_user, source, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "import_storage_path", tmp_path)
    login(client)
    batch = upload_csv(client, source).json()
    client.put(
        f"/api/v1/imports/{batch['id']}/mapping",
        json={"version": batch["version"], "mapping": MAPPING},
        headers=csrf_headers(client),
    )
    headers = {**csrf_headers(client), "Idempotency-Key": "synthetic-import-repeat"}

    first = client.post(f"/api/v1/imports/{batch['id']}/start", headers=headers)
    second = client.post(f"/api/v1/imports/{batch['id']}/start", headers=headers)

    assert first.status_code == second.status_code == 202
    assert first.json()["job_id"] == second.json()["job_id"]
