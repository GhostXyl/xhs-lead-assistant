from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import ICPRule, User
from ...schemas.companies import RuleCreate
from ...services.prospecting.service import create_rule_version, publish_rule
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/icp-rules", tags=["icp"])


def rule_payload(rule: ICPRule) -> dict:
    return {
        "id": str(rule.id),
        "name": rule.name,
        "version": rule.version,
        "definition": rule.definition,
        "status": rule.status,
        "published_at": rule.published_at.isoformat() if rule.published_at else None,
    }


@router.get("")
def list_rules(db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    rules = db.scalars(select(ICPRule).where(ICPRule.org_id == actor.org_id).order_by(ICPRule.created_at.desc())).all()
    return {"items": [rule_payload(rule) for rule in rules]}


@router.post("", status_code=201)
def create_rule(
    payload: RuleCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("operator")(actor)
    rule = create_rule_version(db, actor, payload.name, payload.definition)
    db.commit()
    return rule_payload(rule)


@router.post("/{rule_id}/publish")
def publish(rule_id: str, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("operator")(actor)
    try:
        rule = db.get(ICPRule, UUID(rule_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "ICP 规则不存在") from error
    if not rule or rule.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "ICP 规则不存在")
    publish_rule(db, rule, actor)
    db.commit()
    return rule_payload(rule)
