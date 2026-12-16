from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import DomainError, not_found
from .models import KnowledgeItem
from .time import ensure_utc, utcnow


def is_effective(item: KnowledgeItem) -> bool:
    now = utcnow()
    return (
        item.status == "PUBLISHED"
        and (item.effective_at is None or ensure_utc(item.effective_at) <= now)
        and (item.expires_at is None or ensure_utc(item.expires_at) > now)
    )


def retrieve_knowledge(db: Session, source_content_ref: str | None) -> list[KnowledgeItem]:
    items = db.scalars(
        select(KnowledgeItem).where(KnowledgeItem.status == "PUBLISHED").order_by(KnowledgeItem.version.desc())
    ).all()
    effective = [item for item in items if is_effective(item)]
    if source_content_ref:
        source_items = [item for item in effective if item.note_ref == source_content_ref]
        if source_items:
            source_ids = {item.id for item in source_items}
            return source_items + [item for item in effective if item.id not in source_ids]
    return effective


def publish_knowledge(db: Session, item_id: str, actor_id: str) -> KnowledgeItem:
    item = db.get(KnowledgeItem, item_id)
    if item is None:
        raise not_found("知识卡片")
    if item.status == "PUBLISHED":
        return item
    if not item.facts and not item.faq:
        raise DomainError("空知识卡片不能发布", 422, "empty_knowledge")
    previous = db.scalars(select(KnowledgeItem).where(KnowledgeItem.note_ref == item.note_ref)).all()
    for old in previous:
        if old.id != item.id and old.status == "PUBLISHED":
            old.status = "ARCHIVED"
    item.status = "PUBLISHED"
    item.effective_at = item.effective_at or utcnow()
    return item
