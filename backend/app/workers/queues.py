from ...config import get_settings

LOGICAL_QUEUES = ("imports", "enrichment", "ai", "outreach", "maintenance")


def queue_names(prefix: str | None = None) -> list[str]:
    actual_prefix = get_settings().queue_prefix if prefix is None else prefix
    return [f"{actual_prefix}{name}" for name in LOGICAL_QUEUES]
