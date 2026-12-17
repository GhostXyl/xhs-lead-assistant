from datetime import UTC, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...errors import DomainError
from ...models import (
    Company,
    CompanyFact,
    EvidenceItem,
    ICPRule,
    Lead,
    LeadStateHistory,
    ScoreResult,
    User,
    utc_now,
)
from ..audit.service import append_audit
from ..outreach.locks import lock_lead_for_update

SCORE_FIELDS = (
    "target_region",
    "target_industry",
    "verified_qualification",
    "company_size_band",
    "evidence_recency",
    "own_inbound_intent",
)


def calculate_score(
    company: Company, facts: list[CompanyFact], origin: str, rule: ICPRule, evidence: list[EvidenceItem]
) -> dict:
    definition = rule.definition
    weights = definition.get("weights", {})
    targets = definition.get("targets", {})
    missing = []
    breakdown = []
    evidence_ids = set()

    def fact_value(field_name: str, fact_kind: str | None = None):
        for fact in facts:
            if fact.field_name == field_name and (fact_kind is None or fact.fact_kind == fact_kind):
                if fact.evidence_id:
                    evidence_ids.add(str(fact.evidence_id))
                return fact.value_json
        return None

    def add(field, score, matched, reason):
        breakdown.append(
            {
                "rule": field,
                "score": int(score),
                "max_score": int(weights.get(field, 0)),
                "matched": bool(matched),
                "reason": reason,
            }
        )

    region = company.region
    if not region:
        missing.append("target_region")
        add("target_region", 0, False, "地区缺失")
    else:
        matched = region in targets.get("regions", [])
        add("target_region", weights.get("target_region", 0) if matched else 0, matched, region)

    industry = fact_value("industry")
    if industry is None:
        missing.append("target_industry")
        add("target_industry", 0, False, "行业缺失")
    else:
        matched = industry in targets.get("industries", [])
        add("target_industry", weights.get("target_industry", 0) if matched else 0, matched, str(industry))

    required_kind = (
        definition.get("rules", {}).get("verified_qualification", {}).get("require_fact_kind", "human_confirmed")
    )
    qualification = fact_value("qualification", required_kind)
    if qualification is None:
        missing.append("verified_qualification")
        add("verified_qualification", 0, False, f"缺少 {required_kind} 资质")
    else:
        add("verified_qualification", weights.get("verified_qualification", 0), True, str(qualification))

    size_band = fact_value("company_size_band")
    if size_band is None:
        missing.append("company_size_band")
        add("company_size_band", 0, False, "规模区间缺失")
    else:
        add("company_size_band", weights.get("company_size_band", 0), True, str(size_band))

    now = utc_now()
    recent_evidence = []
    for item in evidence:
        observed = item.published_at or item.fetched_at
        if observed and observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        if observed and observed >= now - timedelta(days=365):
            recent_evidence.append(item)
            evidence_ids.add(str(item.id))
    if not recent_evidence:
        missing.append("evidence_recency")
        add("evidence_recency", 0, False, "缺少一年内证据")
    else:
        add("evidence_recency", weights.get("evidence_recency", 0), True, "存在一年内证据")

    allowed_origins = definition.get("rules", {}).get("own_inbound_intent", {}).get("allowed_origins", ["inbound"])
    inbound = origin in allowed_origins
    add("own_inbound_intent", weights.get("own_inbound_intent", 0) if inbound else 0, inbound, origin)
    return {
        "total_score": sum(item["score"] for item in breakdown),
        "breakdown": breakdown,
        "missing_fields": missing,
        "evidence_ids": sorted(evidence_ids),
        "rule_version": rule.version,
        "pass_score": definition.get("pass_score", 60),
    }


def score_lead(db: Session, lead_id: UUID, rule_id: UUID) -> ScoreResult:
    lead = db.get(Lead, lead_id)
    rule = db.get(ICPRule, rule_id)
    if not lead or not rule or lead.org_id != rule.org_id or rule.status != "published":
        raise DomainError(409, "INVALID_STATE_TRANSITION", "线索或已发布规则不可用")
    company = db.get(Company, lead.company_id)
    facts = db.scalars(
        select(CompanyFact).where(CompanyFact.company_id == company.id).order_by(CompanyFact.created_at.desc())
    ).all()
    evidence_id_values = [fact.evidence_id for fact in facts if fact.evidence_id]
    evidence = (
        db.scalars(select(EvidenceItem).where(EvidenceItem.id.in_(evidence_id_values))).all()
        if evidence_id_values
        else []
    )
    values = calculate_score(company, facts, lead.origin, rule, evidence)
    result = ScoreResult(
        org_id=lead.org_id,
        lead_id=lead.id,
        rule_id=rule.id,
        total_score=values["total_score"],
        breakdown=values["breakdown"],
        missing_fields=values["missing_fields"],
        evidence_ids=values["evidence_ids"],
    )
    db.add(result)
    db.flush()
    return result


def transition_lead_state(lead: Lead, action: str, reason: str) -> str:
    transitions = {
        ("candidate", "confirm"): "qualified",
        ("candidate", "disqualify"): "disqualified",
        ("qualified", "disqualify"): "disqualified",
        ("qualified", "start_nurturing"): "nurturing",
    }
    if (lead.status, action) not in transitions or (action in {"confirm", "disqualify"} and not reason.strip()):
        raise DomainError(409, "INVALID_STATE_TRANSITION", "线索状态转换无效")
    return transitions[(lead.status, action)]


def change_lead_state(db: Session, lead: Lead, actor: User, action: str, reason: str, version: int) -> Lead:
    lock_lead_for_update(db, lead.id)
    lead = db.scalar(select(Lead).where(Lead.id == lead.id).with_for_update().execution_options(populate_existing=True))
    if lead.version != version:
        raise DomainError(409, "VERSION_CONFLICT", "线索版本已变化")
    before = lead.status
    after = transition_lead_state(lead, action, reason)
    lead.status = after
    lead.version += 1
    if action == "confirm":
        lead.qualified_by = actor.id
        lead.qualified_at = utc_now()
    if action == "disqualify":
        lead.disqualification_reason = reason
        from ...models import OutreachTask

        tasks = db.scalars(
            select(OutreachTask).where(
                OutreachTask.lead_id == lead.id,
                OutreachTask.status.in_(["draft", "pending_review", "approved", "queued"]),
            )
        ).all()
        for task in tasks:
            task.status = "cancelled"
            task.last_error = "LEAD_INELIGIBLE"
            task.version += 1
            append_audit(
                db,
                actor.id,
                "outreach.cancel",
                "outreach_task",
                task.id,
                after={"reason": "LEAD_INELIGIBLE"},
            )
    if action == "start_nurturing":
        lead.owner_id = actor.id
    db.add(LeadStateHistory(lead_id=lead.id, from_status=before, to_status=after, actor_id=actor.id, reason=reason))
    append_audit(
        db,
        actor.id,
        f"lead.{action}",
        "lead",
        lead.id,
        before={"status": before, "version": version},
        after={"status": after, "version": lead.version},
        metadata_safe={"reason": reason},
    )
    return lead


def create_candidate_lead(db: Session, company: Company, actor: User, origin: str, key: str) -> Lead:
    existing = db.scalar(select(Lead).where(Lead.idempotency_key == key))
    if existing:
        return existing
    if origin not in {"prospecting", "inbound", "manual"}:
        raise DomainError(422, "VALIDATION_ERROR", "线索来源无效")
    lead = Lead(org_id=company.org_id, company_id=company.id, origin=origin, idempotency_key=key)
    db.add(lead)
    db.flush()
    append_audit(db, actor.id, "lead.create", "lead", lead.id, after={"status": "candidate", "origin": origin})
    return lead


def create_rule_version(db: Session, actor: User, name: str, definition: dict) -> ICPRule:
    version = (
        db.scalar(select(func.max(ICPRule.version)).where(ICPRule.org_id == actor.org_id, ICPRule.name == name)) or 0
    )
    rule = ICPRule(org_id=actor.org_id, name=name, version=version + 1, definition=definition, created_by=actor.id)
    db.add(rule)
    db.flush()
    return rule


def publish_rule(db: Session, rule: ICPRule, actor: User) -> ICPRule:
    if rule.status != "draft":
        raise DomainError(409, "INVALID_STATE_TRANSITION", "已发布规则不可原地修改")
    definition = rule.definition
    if not isinstance(definition.get("weights"), dict) or any(
        field not in definition["weights"] for field in SCORE_FIELDS
    ):
        raise DomainError(422, "VALIDATION_ERROR", "ICP 权重定义不完整")
    if any(not isinstance(value, int) or value < 0 for value in definition["weights"].values()):
        raise DomainError(422, "VALIDATION_ERROR", "ICP 权重必须为非负整数")
    if not isinstance(definition.get("pass_score"), int) or not 0 <= definition["pass_score"] <= 100:
        raise DomainError(422, "VALIDATION_ERROR", "ICP 合格线无效")
    rule.status = "published"
    rule.published_at = utc_now()
    append_audit(db, actor.id, "icp.publish", "icp_rule", rule.id, after={"version": rule.version})
    return rule
