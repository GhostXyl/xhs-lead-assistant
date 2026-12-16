from datetime import timedelta

from ...config import get_settings
from ...errors import DomainError
from ...models import DataSource, User, utc_now
from ..audit.service import append_audit

COMMERCIAL_USES = {"allowed", "restricted", "prohibited", "unknown"}
PERSONAL_DATA = {"none", "possible", "contains"}
MODES = {"demo", "file", "online", "manual"}


def enable_source(db, source: DataSource, actor: User) -> DataSource:
    if (
        source.mode not in MODES
        or source.commercial_use not in COMMERCIAL_USES
        or source.personal_data not in PERSONAL_DATA
    ):
        raise DomainError(422, "SOURCE_REVIEW_REQUIRED", "来源准入字段无效")
    if source.commercial_use == "unknown" and source.allowed_use != "review_only":
        raise DomainError(422, "SOURCE_REVIEW_REQUIRED", "许可未知时仅允许人工核验")
    if source.personal_data in {"possible", "contains"} and not source.retention_days:
        raise DomainError(422, "SOURCE_REVIEW_REQUIRED", "包含个人信息时必须设置保留期限")
    if source.mode == "online":
        if (
            not source.terms_url
            or not source.terms_url.startswith("https://")
            or not source.automation_allowed
            or not source.reviewed_at
            or not source.reviewed_by
            or not source.review_due_at
            or source.review_due_at <= utc_now()
        ):
            raise DomainError(422, "SOURCE_REVIEW_REQUIRED", "在线来源条款、复核或自动化授权不完整")
        if not get_settings().online_connectors_enabled:
            raise DomainError(409, "SOURCE_DISABLED", "在线连接器总开关未启用")
    before = {"enabled": source.enabled, "version": source.version}
    source.enabled = True
    source.version += 1
    append_audit(
        db,
        actor.id,
        "source.enable",
        "data_source",
        source.id,
        before=before,
        after={"enabled": True, "version": source.version},
    )
    return source


def review_source(db, source: DataSource, actor: User, values: dict, version: int, mark_reviewed: bool) -> DataSource:
    if source.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "数据源版本已变化")
    before = {"version": source.version, "enabled": source.enabled}
    for field, value in values.items():
        if hasattr(source, field) and field not in {"enabled", "org_id", "reviewed_by", "reviewed_at"}:
            setattr(source, field, value)
    if mark_reviewed:
        source.reviewed_at = utc_now()
        source.reviewed_by = actor.id
        source.review_due_at = utc_now() + timedelta(days=90)
    source.enabled = False
    source.version += 1
    append_audit(
        db,
        actor.id,
        "source.review",
        "data_source",
        source.id,
        before=before,
        after={"version": source.version, "enabled": source.enabled},
    )
    return source
