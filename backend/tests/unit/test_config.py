import pytest

from app.config import Settings


def test_default_configuration_is_offline():
    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.data_mode == "demo"
    assert settings.ai_provider == "mock"
    assert settings.mail_provider == "mailpit"
    assert settings.enable_real_sending is False
    assert settings.online_connectors_enabled is False


def test_real_sending_with_mailpit_is_rejected():
    with pytest.raises(ValueError, match="Mailpit"):
        Settings(_env_file=None, mail_provider="mailpit", enable_real_sending=True)


def test_production_with_mailpit_is_rejected():
    with pytest.raises(ValueError, match="production"):
        Settings(_env_file=None, app_env="production", mail_provider="mailpit")


def test_online_mode_requires_explicit_connector_switch():
    with pytest.raises(ValueError, match="Online"):
        Settings(_env_file=None, data_mode="online", online_connectors_enabled=False)
