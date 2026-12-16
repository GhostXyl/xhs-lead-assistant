import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DataSource, FormDefinition, ICPRule, Organization, User, utc_now
from .security import hash_password

DEMO_PASSWORD = "DemoPass123!"
DEMO_ROLES = ("admin", "operator", "sales", "approver", "auditor")
DEMO_NOTICE = (
    "处理者：AI Sales 合成演示组织，联系方式 privacy@example.invalid。处理目的：回应主动询价及用户单独选择的更新订阅。"
    "处理方式：在线表单收集、存储和人工跟进。字段：姓名、企业、邮箱、电话和留言。保存期限：30 天。"
    "您可以通过权利入口行使查阅、更正、删除和撤回权利。"
)
DEMO_FIELDS = [
    {"name": "name", "type": "text", "label": "姓名", "required": True},
    {"name": "company", "type": "company", "label": "企业", "required": True},
    {"name": "email", "type": "email", "label": "邮箱", "required": True},
    {"name": "phone", "type": "phone", "label": "电话", "required": False},
    {"name": "message", "type": "textarea", "label": "咨询内容", "required": True},
]


def seed_demo_data(db: Session) -> dict:
    organization = db.scalar(select(Organization).where(Organization.name == "Synthetic Demo Org"))
    if not organization:
        organization = Organization(name="Synthetic Demo Org")
        db.add(organization)
        db.flush()

    users = {}
    for role in DEMO_ROLES:
        email = f"{role}@example.invalid"
        user = db.scalar(select(User).where(User.org_id == organization.id, User.email == email))
        if not user:
            user = User(
                org_id=organization.id,
                email=email,
                password_hash=hash_password(DEMO_PASSWORD),
                role=role,
            )
            db.add(user)
            db.flush()
        users[role] = user

    source = db.scalar(
        select(DataSource).where(DataSource.org_id == organization.id, DataSource.name == "Synthetic company fixtures")
    )
    if not source:
        source = DataSource(
            org_id=organization.id,
            name="Synthetic company fixtures",
            publisher="AI Sales",
            mode="demo",
            source_type="synthetic",
            acquisition_method="repository_fixture",
            allowed_use="development_and_testing",
            commercial_use="allowed",
            automation_allowed=False,
            personal_data="possible",
            retention_days=30,
            enabled=True,
            reviewed_at=utc_now(),
            reviewed_by=users["admin"].id,
        )
        db.add(source)
        db.flush()

    rule = db.scalar(
        select(ICPRule).where(ICPRule.org_id == organization.id, ICPRule.name == "Demo ICP", ICPRule.version == 1)
    )
    if not rule:
        definition = json.loads(
            (Path(__file__).resolve().parents[2] / "fixtures" / "icp_demo.json").read_text(encoding="utf-8")
        )
        rule = ICPRule(
            org_id=organization.id,
            name="Demo ICP",
            version=1,
            definition=definition,
            status="published",
            created_by=users["admin"].id,
            published_at=utc_now(),
        )
        db.add(rule)

    form = db.scalar(
        select(FormDefinition).where(FormDefinition.org_id == organization.id, FormDefinition.slug == "product-inquiry")
    )
    if not form:
        form = FormDefinition(
            org_id=organization.id,
            source_id=source.id,
            slug="product-inquiry",
            name="产品咨询",
            version=1,
            fields=DEMO_FIELDS,
            notice_version="notice-v1",
            notice_text=DEMO_NOTICE,
            status="published",
            settings={"success_message": "已收到您的咨询"},
            created_by=users["admin"].id,
            published_at=utc_now(),
        )
        db.add(form)
    db.commit()
    return {
        "organization_id": str(organization.id),
        "source_id": str(source.id),
        "rule_id": str(rule.id),
        "form_id": str(form.id),
    }
