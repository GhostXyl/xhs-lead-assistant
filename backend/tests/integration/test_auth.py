from sqlalchemy import select

from app.models import LoginAttempt, SessionToken
from tests.conftest import csrf_headers, login


def test_login_me_and_logout_revoke_server_session(client, admin_user, db):
    response = login(client)

    assert response.status_code == 200
    assert "HttpOnly" in response.headers.get_list("set-cookie")[0]
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == admin_user.email
    assert me.json()["role"] == "admin"
    assert me.json()["org_id"] == str(admin_user.org_id)

    raw_token = client.cookies.get("ai_sales_session")
    stored = db.scalar(select(SessionToken))
    assert stored.token_hash != raw_token
    assert stored.revoked_at is None

    logout = client.post("/api/v1/auth/logout", headers=csrf_headers(client))
    assert logout.status_code == 200
    db.refresh(stored)
    assert stored.revoked_at is not None
    assert client.get("/api/v1/auth/me").status_code == 401


def test_login_errors_do_not_reveal_whether_user_exists(client, admin_user):
    wrong_password = login(client, password="WrongPass123!")
    unknown_user = login(client, email="nobody@example.invalid", password="WrongPass123!")

    assert wrong_password.status_code == unknown_user.status_code == 401
    for response in (wrong_password, unknown_user):
        body = response.json()["error"]
        assert body["code"] == "UNAUTHENTICATED"
        assert body["message"] == "邮箱或密码不正确"
        assert body["request_id"]


def test_modifying_request_requires_csrf(client, admin_user):
    login(client)

    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_INVALID"


def test_login_is_rate_limited_after_five_failures(client, admin_user, db):
    for _ in range(5):
        assert login(client, password="WrongPass123!").status_code == 401

    blocked = login(client, password="WrongPass123!")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert login(client).status_code == 429
    assert db.query(LoginAttempt).count() >= 5


def test_disabled_user_session_is_rejected(client, admin_user, db):
    login(client)
    admin_user.status = "disabled"
    db.commit()

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
