import io
import json
from urllib.parse import parse_qs, urlparse

import pytest
from pydantic import SecretStr

from app.channels.schemas import ProviderError
from app.channels.xiaohongshu_oauth import (
    REFRESH_TOKEN_ENDPOINT,
    XiaohongshuOAuthClient,
    build_authorization_url,
)


def test_official_authorization_url_uses_documented_third_im_scope():
    url = build_authorization_url(
        app_id=123,
        redirect_uri="https://crm.example.com/oauth/xhs/callback",
        state="random-state",
    )
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "ad-market.xiaohongshu.com"
    assert query["appId"] == ["123"]
    assert json.loads(query["scope"][0]) == ["third_im"]
    assert query["redirectUri"] == ["https://crm.example.com/oauth/xhs/callback"]
    assert query["state"] == ["random-state"]


def test_authorization_url_accepts_documented_lead_scope_and_rejects_unknown():
    url = build_authorization_url(123, "https://example.com/callback", "state", ["third_im", "three_im_leads_push"])
    assert json.loads(parse_qs(urlparse(url).query)["scope"][0]) == ["third_im", "three_im_leads_push"]
    with pytest.raises(ValueError):
        build_authorization_url(123, "https://example.com/callback", "state", ["read_all_public_comments"])


class FakeResponse:
    def __init__(self, payload):
        self.body = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self, size):
        return io.BytesIO(self.body).read(size)


def test_refresh_token_uses_official_json_contract(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.method
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data)
        return FakeResponse({
            "code": 0,
            "success": True,
            "data": {
                "access_token": "new-access-token",
                "refresh_token": "new-refresh-token",
                "access_token_expires_in": 86399,
                "refresh_token_expires_in": 2591999,
                "user_id": "authorized-user",
                "scope": "third_im",
            },
        })

    monkeypatch.setattr("app.channels.xiaohongshu_oauth.urlopen", fake_urlopen)
    result = XiaohongshuOAuthClient().refresh_token(123, SecretStr("app-secret"), SecretStr("old-refresh-token"))
    assert captured["url"] == REFRESH_TOKEN_ENDPOINT
    assert captured["method"] == "POST"
    assert captured["timeout"] == 10
    assert captured["body"] == {"app_id": 123, "secret": "app-secret", "refresh_token": "old-refresh-token"}
    assert result.access_token.get_secret_value() == "new-access-token"
    assert "new-access-token" not in repr(result)


def test_refresh_rejection_is_permanent_and_does_not_leak_tokens(monkeypatch):
    monkeypatch.setattr(
        "app.channels.xiaohongshu_oauth.urlopen",
        lambda *args, **kwargs: FakeResponse({"code": 40001, "success": False, "msg": "invalid token"}),
    )
    with pytest.raises(ProviderError) as caught:
        XiaohongshuOAuthClient().refresh_token(123, SecretStr("never-print-secret"), SecretStr("never-print-token"))
    assert caught.value.temporary is False
    assert "never-print-secret" not in str(caught.value)
    assert "never-print-token" not in str(caught.value)
