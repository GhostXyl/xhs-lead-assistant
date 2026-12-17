from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    app_env: str = "development"
    app_name: str = "AI Sales"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+psycopg://ai_sales:local-development-only@localhost:5432/ai_sales"
    redis_url: str = "redis://localhost:6379/0"
    queue_prefix: str = ""
    secret_key: str = "development-only-change-me"
    session_cookie_secure: bool = False

    data_mode: str = "demo"
    enabled_connectors: str = "demo,file,manual"
    online_connectors_enabled: bool = False
    ai_provider: str = "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    ai_timeout_seconds: int = 60

    mail_provider: str = "mailpit"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    mail_from_address: str = "demo@example.invalid"
    mail_from_name: str = "AI Sales Demo"
    enable_real_sending: bool = False
    outreach_daily_limit: int = 20
    outreach_recipient_cooldown_days: int = 30
    outreach_max_attempts: int = 3

    evidence_storage_path: Path = ROOT_DIR / "var" / "evidence"
    import_storage_path: Path = ROOT_DIR / "var" / "imports"
    import_max_file_mb: int = 20
    import_max_rows: int = 50000
    import_max_uncompressed_mb: int = 100
    http_fetch_max_bytes: int = 5242880
    http_fetch_timeout_seconds: int = 10
    candidate_threshold: float = 0.80
    public_form_rate_limit: int = 10
    public_body_max_bytes: int = 65536
    export_storage_path: Path = ROOT_DIR / "var" / "exports"
    log_level: str = "INFO"

    @model_validator(mode="after")
    def validate_safe_combinations(self):
        if self.mail_provider == "mailpit" and self.enable_real_sending:
            raise ValueError("Mailpit cannot perform real sending")
        if self.app_env == "production" and self.mail_provider == "mailpit":
            raise ValueError("Mailpit is not allowed in production")
        if self.app_env == "production":
            if self.secret_key == "development-only-change-me" or len(self.secret_key) < 32:
                raise ValueError("Production requires a non-default secret key with at least 32 characters")
            if not self.session_cookie_secure:
                raise ValueError("Production requires SESSION_COOKIE_SECURE=true")
            if not self.app_base_url.startswith("https://"):
                raise ValueError("Production requires an HTTPS base URL")
        if self.data_mode == "online" and not self.online_connectors_enabled:
            raise ValueError("Online data mode requires ONLINE_CONNECTORS_ENABLED=true")
        if self.enable_real_sending:
            if self.mail_provider != "smtp":
                raise ValueError("Real sending requires the SMTP provider")
            if self.mail_from_address.endswith(".invalid"):
                raise ValueError("Real sending requires a real sender address")
            if self.secret_key == "development-only-change-me":
                raise ValueError("Real sending requires a non-development secret key")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
