from sqlalchemy import select
from sqlalchemy.orm import Session

from .course_knowledge import COURSE_KNOWLEDGE
from .models import ChannelAccount, KnowledgeItem
from .time import utcnow


def _is_demo_item(item: KnowledgeItem) -> bool:
    return "演示" in item.title or any("演示" in fact or "占位" in fact for fact in item.facts)


def seed_local_data(db: Session) -> None:
    account = db.scalar(select(ChannelAccount).where(
        ChannelAccount.provider == "mock",
        ChannelAccount.external_ref == "mock-account",
    ))
    if account is None:
        account = ChannelAccount(
            name="亚商汇本地测试账号",
            provider="mock",
            external_ref="mock-account",
            status="ACTIVE",
            ai_enabled=True,
        )
        db.add(account)

    for data in COURSE_KNOWLEDGE:
        item = db.scalar(select(KnowledgeItem).where(
            KnowledgeItem.note_ref == data["note_ref"],
        ).order_by(KnowledgeItem.version.desc()).limit(1))
        if item is None:
            db.add(KnowledgeItem(**data, version=1, status="PUBLISHED", effective_at=utcnow()))
        elif _is_demo_item(item):
            for key, value in data.items():
                setattr(item, key, value)
            item.status = "PUBLISHED"
            item.effective_at = utcnow()
    db.commit()
