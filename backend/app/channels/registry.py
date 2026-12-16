from ..config import get_settings
from ..errors import DomainError
from .mock import MockChannelAdapter

mock_adapter = MockChannelAdapter()


def get_adapter(provider: str | None = None) -> MockChannelAdapter:
    provider = provider or get_settings().channel_provider
    if provider == "mock":
        return mock_adapter
    raise DomainError("仅支持 mock；真实服务商需根据正式文档实现 Adapter", 400, "unsupported_provider")
