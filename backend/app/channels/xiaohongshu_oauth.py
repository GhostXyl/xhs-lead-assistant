import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from pydantic import BaseModel, Field, SecretStr

from .schemas import ProviderError

AUTHORIZATION_ENDPOINT = "https://ad-market.xiaohongshu.com/auth"
REFRESH_TOKEN_ENDPOINT = "https://adapi.xiaohongshu.com/api/open/oauth2/refresh_token"
DOCUMENTED_SCOPES = {"third_im", "three_im_leads_push"}


class TokenBundle(BaseModel):
    access_token: SecretStr
    refresh_token: SecretStr
    access_token_expires_in: int = Field(gt=0)
    refresh_token_expires_in: int = Field(gt=0)
    user_id: str | None = None
    scope: str | None = None


def build_authorization_url(
    app_id: int,
    redirect_uri: str,
    state: str,
    scopes: list[str] | None = None,
) -> str:
    if app_id <= 0:
        raise ValueError("app_id must be positive")
    if not redirect_uri.startswith(("https://", "http://")):
        raise ValueError("redirect_uri must be an HTTP(S) URL")
    if not state or len(state) > 256:
        raise ValueError("state is required and must not exceed 256 characters")
    scopes = scopes or ["third_im"]
    if not scopes or any(scope not in DOCUMENTED_SCOPES for scope in scopes):
        raise ValueError("Only officially documented scopes are accepted")
    query = urlencode({
        "appId": str(app_id),
        "scope": json.dumps(scopes, separators=(",", ":")),
        "redirectUri": redirect_uri,
        "state": state,
    })
    return f"{AUTHORIZATION_ENDPOINT}?{query}"


class XiaohongshuOAuthClient:
    def refresh_token(self, app_id: int, secret: SecretStr, refresh_token: SecretStr) -> TokenBundle:
        request = Request(
            REFRESH_TOKEN_ENDPOINT,
            method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps({
                "app_id": app_id,
                "secret": secret.get_secret_value(),
                "refresh_token": refresh_token.get_secret_value(),
            }).encode(),
        )
        try:
            with urlopen(request, timeout=10) as response:
                body = response.read(1_000_001)
        except HTTPError as error:
            temporary = error.code == 429 or error.code >= 500
            raise ProviderError(
                "OAUTH_HTTP_ERROR",
                f"小红书 Token 刷新请求返回 HTTP {error.code}",
                temporary=temporary,
            ) from error
        except URLError as error:
            raise ProviderError("OAUTH_NETWORK_ERROR", "小红书 Token 刷新网络请求失败", temporary=True) from error
        if len(body) > 1_000_000:
            raise ProviderError("OAUTH_RESPONSE_TOO_LARGE", "小红书 Token 响应过大", temporary=False)
        try:
            payload: dict[str, Any] = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("OAUTH_INVALID_RESPONSE", "小红书 Token 响应不是有效 JSON", temporary=False) from error
        if payload.get("code") != 0 or payload.get("success") is not True:
            raise ProviderError("OAUTH_REFRESH_REJECTED", "小红书拒绝了 Token 刷新，请重新授权", temporary=False)
        try:
            return TokenBundle.model_validate(payload["data"])
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderError("OAUTH_INVALID_RESPONSE", "小红书 Token 响应缺少必要字段", temporary=False) from error
