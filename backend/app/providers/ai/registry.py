from ...config import get_settings
from ...errors import DomainError
from .mock import MockAIProvider
from .ollama import OllamaAIProvider


def get_ai_provider(name: str | None = None):
    provider = name or get_settings().ai_provider
    if provider == "mock":
        return MockAIProvider()
    if provider == "ollama":
        settings = get_settings()
        return OllamaAIProvider(settings.ollama_base_url, settings.ollama_model, settings.ai_timeout_seconds)
    raise DomainError(503, "AI_UNAVAILABLE", "不支持的 AI Provider")
