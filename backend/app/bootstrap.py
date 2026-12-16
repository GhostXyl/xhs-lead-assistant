from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DataSource, Organization, User, utc_now
from .security import hash_password

DEMO_PASSWORD = "DemoPass123!"
DEMO_ROLES = ("admin", "operator", "sales", "approver", "auditor")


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
            personal_data="none",
            retention_days=30,
            enabled=True,
            reviewed_at=utc_now(),
            reviewed_by=users["admin"].id,
        )
        db.add(source)
    db.commit()
    return {"organization_id": str(organization.id), "source_id": str(source.id)}
