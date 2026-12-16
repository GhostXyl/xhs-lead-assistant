from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import Company, FormSubmission, Lead, OutreachTask, SuppressionEntry, User
from ..deps import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    def count(model, *conditions):
        return db.scalar(select(func.count(model.id)).where(model.org_id == actor.org_id, *conditions))

    recent = db.scalars(
        select(OutreachTask)
        .where(OutreachTask.org_id == actor.org_id)
        .order_by(OutreachTask.created_at.desc())
        .limit(5)
    ).all()
    return {
        "companies": count(Company, Company.status == "active"),
        "leads": count(Lead, Lead.status.in_(["candidate", "qualified", "nurturing"])),
        "qualified_leads": count(Lead, Lead.status.in_(["qualified", "nurturing"])),
        "submissions": count(FormSubmission),
        "pending_review": count(OutreachTask, OutreachTask.status == "pending_review"),
        "local_deliveries": count(OutreachTask, OutreachTask.status == "sent"),
        "suppressions": count(SuppressionEntry, SuppressionEntry.active.is_(True)),
        "recent_tasks": [
            {"id": str(task.id), "subject": task.subject, "status": task.status, "version": task.version}
            for task in recent
        ],
    }
