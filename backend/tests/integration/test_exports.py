from app.models import Company
from app.workers.jobs import execute_job
from tests.conftest import TestingSessionLocal, csrf_headers, login


def test_company_export_is_async_and_formula_safe(client, admin_user, organization, db, tmp_path, monkeypatch):
    from app.config import get_settings

    export_root = tmp_path / "exports"
    monkeypatch.setattr(get_settings(), "export_storage_path", export_root)
    db.add(
        Company(
            org_id=organization.id,
            legal_name='=HYPERLINK("https://invalid")',
            normalized_name="formula",
            country_code="CN",
        )
    )
    db.commit()
    login(client)

    response = client.post("/api/v1/exports/companies", headers=csrf_headers(client))

    assert response.status_code == 202, response.text
    execute_job(response.json()["job_id"], session_factory=TestingSessionLocal)
    download = client.get(
        response.json()["download_url"]
        if "download_url" in response.json()
        else f"/api/v1/exports/{response.json()['job_id']}/download"
    )
    assert download.status_code == 200
    assert "'=HYPERLINK" in download.text
    assert not (export_root / "unsafe.csv").exists()
