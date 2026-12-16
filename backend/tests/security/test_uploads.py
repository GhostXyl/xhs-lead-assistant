from pathlib import Path

from tests.conftest import csrf_headers, login

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures"


def test_sales_cannot_upload_import(client, sales_user, source):
    login(client, "sales@example.invalid")

    response = client.post(
        "/api/v1/imports",
        data={"source_id": str(source.id)},
        files={"file": ("companies.csv", b"legal_name\nExample\n", "text/csv")},
        headers=csrf_headers(client),
    )

    assert response.status_code == 403


def test_file_signature_must_match_extension(client, admin_user, source):
    login(client)

    response = client.post(
        "/api/v1/imports",
        data={"source_id": str(source.id)},
        files={
            "file": (
                "fake.xlsx",
                b"not an office archive",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=csrf_headers(client),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] in {"UNSUPPORTED_FILE_TYPE", "ARCHIVE_UNSAFE"}


def test_disabled_source_rejects_new_upload(client, admin_user, source, db):
    source.enabled = False
    db.commit()
    login(client)

    response = client.post(
        "/api/v1/imports",
        data={"source_id": str(source.id)},
        files={"file": ("companies.csv", b"legal_name\nExample\n", "text/csv")},
        headers=csrf_headers(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SOURCE_DISABLED"
