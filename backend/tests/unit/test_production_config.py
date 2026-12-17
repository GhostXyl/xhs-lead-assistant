import pytest

from app.config import Settings


def test_production_rejects_default_secret_and_insecure_cookie():
    with pytest.raises(ValueError, match="Production"):
        Settings(
            _env_file=None,
            app_env="production",
            mail_provider="smtp",
            enable_real_sending=True,
            mail_from_address="sender@example.com",
            session_cookie_secure=False,
        )


def test_production_requires_https_base_url():
    with pytest.raises(ValueError, match="HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            mail_provider="smtp",
            enable_real_sending=True,
            mail_from_address="sender@example.com",
            secret_key="synthetic-secure-key-with-at-least-32-chars",
            session_cookie_secure=True,
            app_base_url="http://example.com",
        )
