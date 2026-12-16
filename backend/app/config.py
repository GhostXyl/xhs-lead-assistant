from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_name: str = "小红书客户触达与 AI 接待系统"
    environment: str = "local"
    database_url: str = "sqlite:///./xhs_mvp.db"
    channel_provider: str = "mock"
    mock_webhook_secret: str = "local-mock-secret"
    webhook_tolerance_seconds: int = 300
    ai_auto_send_enabled: bool = False
    ai_allowed_account_ids: str = ""
    ai_allowed_hours: str = "00:00-23:59"
    max_outbound_per_contact: int = 5
    max_outbound_per_account: int = 100
    send_window_hours: int = 24
    outbox_max_attempts: int = 5
    outbox_poll_seconds: float = 1.0
    crm_sync_enabled: bool = False
    crm_provider: str = "mock"
    policy_version: str = "v1"
    prompt_version: str = "reply_v1"

    @property
    def allowed_account_ids(self) -> set[str]:
        return {value.strip() for value in self.ai_allowed_account_ids.split(",") if value.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
