from tests.conftest import csrf_headers, login
from tests.integration.test_inbound import NOTICE


def test_custom_email_and_typed_fields_are_supported_and_masked(client, admin_user, source, db):
    fields = [
        {"name": "name", "type": "text", "label": "姓名", "required": True},
        {"name": "company", "type": "company", "label": "企业", "required": True},
        {"name": "work_email", "type": "email", "label": "工作邮箱", "required": True},
        {"name": "topic", "type": "select", "label": "主题", "required": True, "options": ["产品", "服务"]},
        {"name": "interests", "type": "multiselect", "label": "兴趣", "required": False, "options": ["A", "B"]},
        {"name": "accepted", "type": "checkbox", "label": "必要确认", "required": True},
    ]
    login(client)
    created = client.post(
        "/api/v1/forms",
        json={
            "name": "自定义字段表单",
            "slug": "custom-fields",
            "fields": fields,
            "notice_version": "custom-notice-v1",
            "notice_text": NOTICE,
            "source_id": str(source.id),
            "settings": {"success_message": "已收到您的咨询"},
        },
        headers=csrf_headers(client),
    )
    form = created.json()
    client.post(f"/api/v1/forms/{form['id']}/publish", headers=csrf_headers(client))
    client.cookies.clear()
    response = client.post(
        "/api/public/v1/forms/custom-fields/submissions",
        json={
            "values": {
                "name": "自定义联系人",
                "company": "自定义字段企业",
                "work_email": "work@example.invalid",
                "topic": "产品",
                "interests": ["A", "B"],
                "accepted": True,
            },
            "notice_version": "custom-notice-v1",
            "consent": {"requested_followup": True, "marketing_updates": False},
            "dedupe_key": "custom-form-dedupe-001",
            "website": "",
        },
    )
    assert response.status_code == 202, response.text
    login(client)
    listing = client.get(f"/api/v1/forms/{form['id']}/submissions")
    assert listing.status_code == 200
    assert "work@example.invalid" not in listing.text
    values = listing.json()["items"][0]["values"]
    assert values["work_email"] == "w***@example.invalid"
    assert values["interests"] == ["A", "B"]
    assert values["accepted"] is True


def test_select_options_are_required_and_validated(client, admin_user, source):
    login(client)
    response = client.post(
        "/api/v1/forms",
        json={
            "name": "无效选项表单",
            "slug": "invalid-options",
            "fields": [{"name": "topic", "type": "select", "label": "主题", "required": True, "options": []}],
            "notice_version": "notice-v1",
            "notice_text": NOTICE,
            "source_id": str(source.id),
            "settings": {"success_message": "已收到您的咨询"},
        },
        headers=csrf_headers(client),
    )

    assert response.status_code == 422
