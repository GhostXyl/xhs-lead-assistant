from app.config import get_settings
from app.models import (
    Contact,
    ContactPoint,
    FormSubmission,
    Interaction,
    Lead,
    ProcessingRecord,
)
from tests.conftest import csrf_headers, login

NOTICE = (
    "处理者：AI Sales 合成演示组织，联系方式 privacy@example.invalid。处理目的：回应主动询价及用户单独选择的更新订阅。"
    "处理方式：在线表单收集、存储和人工跟进。字段：姓名、企业、邮箱、电话和留言。保存期限：30 天。"
    "您可以通过权利入口行使查阅、更正、删除和撤回权利。"
)
FIELDS = [
    {"name": "name", "type": "text", "label": "姓名", "required": True},
    {"name": "company", "type": "company", "label": "企业", "required": True},
    {"name": "email", "type": "email", "label": "邮箱", "required": True},
    {"name": "phone", "type": "phone", "label": "电话", "required": False},
    {"name": "message", "type": "textarea", "label": "咨询内容", "required": True},
]


def create_form(client, source):
    login(client)
    response = client.post(
        "/api/v1/forms",
        json={
            "name": "产品咨询",
            "slug": "product-inquiry",
            "fields": FIELDS,
            "notice_version": "notice-v1",
            "notice_text": NOTICE,
            "source_id": str(source.id),
            "settings": {"success_message": "已收到您的咨询"},
        },
        headers=csrf_headers(client),
    )
    assert response.status_code == 201, response.text
    form = response.json()
    published = client.post(f"/api/v1/forms/{form['id']}/publish", headers=csrf_headers(client))
    assert published.status_code == 200, published.text
    client.cookies.clear()
    return published.json()


def submission(form, dedupe_key="public-dedupe-001", email="prospect@example.invalid"):
    return {
        "values": {
            "name": "示例联系人",
            "company": "云川智造示例有限公司",
            "email": email,
            "phone": "",
            "message": "请发送产品资料",
        },
        "notice_version": form["notice_version"],
        "consent": {"requested_followup": True, "marketing_updates": False},
        "dedupe_key": dedupe_key,
        "website": "",
    }


def test_public_submission_is_merged_and_idempotent(client, admin_user, source, db):
    form = create_form(client, source)
    public_form = client.get("/api/public/v1/forms/product-inquiry")
    assert public_form.status_code == 200
    assert "source_id" not in public_form.text and "org_id" not in public_form.text
    payload = submission(form)

    first = client.post("/api/public/v1/forms/product-inquiry/submissions", json=payload)
    second = client.post("/api/public/v1/forms/product-inquiry/submissions", json=payload)

    assert first.status_code == second.status_code == 202
    assert "id" not in first.json()
    assert db.query(FormSubmission).count() == 1
    assert db.query(Contact).count() == 1
    assert db.query(Lead).filter_by(origin="inbound").count() == 1
    assert db.query(Interaction).count() == 1
    point = db.query(ContactPoint).one()
    assert point.outreach_eligibility == "eligible_for_requested_followup"
    assert b"prospect@example.invalid" not in point.value_ciphertext.encode()
    processing = db.query(ProcessingRecord).one()
    assert processing.purpose == "requested_followup"
    assert processing.notice_version == "notice-v1"
    assert len(processing.notice_text_hash) == 64

    different_key = submission(form, "public-dedupe-002")
    assert client.post("/api/public/v1/forms/product-inquiry/submissions", json=different_key).status_code == 202
    assert db.query(FormSubmission).count() == 2
    assert db.query(Contact).count() == 1
    assert db.query(Lead).filter_by(origin="inbound").count() == 1


def test_marketing_consent_is_separate_from_requested_followup(client, admin_user, source, db):
    form = create_form(client, source)
    payload = submission(form, email="subscriber@example.invalid")
    payload["consent"] = {"requested_followup": False, "marketing_updates": True}

    response = client.post("/api/public/v1/forms/product-inquiry/submissions", json=payload)

    assert response.status_code == 202
    assert db.query(ProcessingRecord).one().purpose == "marketing_updates"
    assert db.query(ContactPoint).one().outreach_eligibility == "eligible_with_recorded_consent"


def test_honeypot_has_no_database_side_effects(client, admin_user, source, db):
    form = create_form(client, source)
    payload = submission(form)
    payload["website"] = "https://bot.example.invalid"

    response = client.post("/api/public/v1/forms/product-inquiry/submissions", json=payload)

    assert response.status_code == 202
    assert db.query(FormSubmission).count() == 0
    assert db.query(Contact).count() == 0


def test_public_submission_rate_limit_and_body_limit(client, admin_user, source, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "public_form_rate_limit", 3)
    form = create_form(client, source)
    for index in range(3):
        payload = submission(form, f"rate-dedupe-{index}", f"person{index}@example.invalid")
        assert client.post("/api/public/v1/forms/product-inquiry/submissions", json=payload).status_code == 202

    blocked = client.post(
        "/api/public/v1/forms/product-inquiry/submissions",
        json=submission(form, "rate-dedupe-final", "blocked@example.invalid"),
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"

    oversized = submission(form, "oversized-dedupe", "large@example.invalid")
    oversized["values"]["message"] = "长" * 70000
    response = client.post("/api/public/v1/forms/product-inquiry/submissions", json=oversized)
    assert response.status_code == 413


def test_internal_submission_list_masks_contact_values(client, admin_user, source, db):
    form = create_form(client, source)
    client.post("/api/public/v1/forms/product-inquiry/submissions", json=submission(form))
    client.cookies.clear()
    login(client)

    response = client.get(f"/api/v1/forms/{form['id']}/submissions")

    assert response.status_code == 200
    assert "prospect@example.invalid" not in response.text
    assert response.json()["items"][0]["processing"]["purpose"] == "requested_followup"
