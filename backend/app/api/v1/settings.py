import socket

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ...config import get_settings
from ...errors import DomainError
from ...models import User
from ..deps import require_csrf, require_roles

router = APIRouter(prefix="/settings", tags=["settings"])


class ConnectionTest(BaseModel):
    provider: str


@router.get("/providers")
def providers(actor: User = Depends(require_roles("admin"))):
    settings = get_settings()
    return {
        "data_mode": settings.data_mode,
        "ai_provider": settings.ai_provider,
        "ai_label": "测试生成器" if settings.ai_provider == "mock" else "本地 Ollama",
        "ollama_model_configured": bool(settings.ollama_model),
        "mail_provider": settings.mail_provider,
        "mail_label": "本地捕获" if settings.mail_provider == "mailpit" else "SMTP",
        "online_connectors_enabled": settings.online_connectors_enabled,
        "real_sending_enabled": settings.enable_real_sending,
        "daily_limit": settings.outreach_daily_limit,
        "recipient_cooldown_days": settings.outreach_recipient_cooldown_days,
    }


@router.post("/test")
def test_connection(payload: ConnectionTest, actor: User = Depends(require_csrf)):
    require_roles("admin")(actor)
    settings = get_settings()
    if payload.provider == "mock":
        return {"status": "ok", "message": "确定性测试生成器可用"}
    if payload.provider == "mailpit":
        try:
            with socket.create_connection((settings.smtp_host, settings.smtp_port), timeout=2):
                return {"status": "ok", "message": "Mailpit SMTP 可用"}
        except OSError as error:
            raise DomainError(503, "MAIL_TEMPORARY_FAILURE", "Mailpit 不可用") from error
    if payload.provider == "ollama":
        try:
            response = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3)
            response.raise_for_status()
            return {"status": "ok", "message": "Ollama 服务可连接，模型能力仍需独立核验"}
        except httpx.HTTPError as error:
            raise DomainError(503, "AI_UNAVAILABLE", "Ollama 不可用") from error
    raise DomainError(422, "VALIDATION_ERROR", "不支持的连接测试")
