import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import app
from app.models import Base, DataSource, Organization, User
from app.security import hash_password

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://ai_sales:local-development-only@localhost:5432/ai_sales_test",
)
IS_SQLITE = DATABASE_URL.startswith("sqlite")
if IS_SQLITE:
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    if "test" not in DATABASE_URL.rsplit("/", 1)[-1]:
        raise RuntimeError("Integration tests require a dedicated test database")
    engine = create_engine(DATABASE_URL)
TestingSessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
DEMO_PASSWORD = "DemoPass123!"


def alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", DATABASE_URL)
    return config


@pytest.fixture(scope="session", autouse=True)
def schema() -> Iterator[None]:
    if IS_SQLITE:
        Base.metadata.create_all(engine)
    else:
        command.upgrade(alembic_config(), "head")
    yield
    if IS_SQLITE:
        Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def clean_database() -> Iterator[None]:
    if IS_SQLITE:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    else:
        with engine.begin() as connection:
            for table in reversed(Base.metadata.sorted_tables):
                connection.execute(table.delete())
    yield


@pytest.fixture
def db() -> Iterator[Session]:
    session = TestingSessionLocal()
    yield session
    session.close()


@pytest.fixture
def client() -> Iterator[TestClient]:
    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def organization(db: Session) -> Organization:
    record = Organization(name="Synthetic Demo Org")
    db.add(record)
    db.commit()
    return record


def make_user(db: Session, organization: Organization, role: str = "admin") -> User:
    user = User(
        org_id=organization.id,
        email=f"{role}@example.invalid",
        password_hash=hash_password(DEMO_PASSWORD),
        role=role,
    )
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def admin_user(db: Session, organization: Organization) -> User:
    return make_user(db, organization, "admin")


@pytest.fixture
def sales_user(db: Session, organization: Organization) -> User:
    return make_user(db, organization, "sales")


@pytest.fixture
def auditor_user(db: Session, organization: Organization) -> User:
    return make_user(db, organization, "auditor")


@pytest.fixture
def source(db: Session, organization: Organization) -> DataSource:
    record = DataSource(
        org_id=organization.id,
        name="Synthetic source",
        publisher="AI Sales fixtures",
        mode="demo",
        source_type="synthetic",
        commercial_use="allowed",
        personal_data="none",
        enabled=True,
        automation_allowed=False,
    )
    db.add(record)
    db.commit()
    return record


def login(client: TestClient, email: str = "admin@example.invalid", password: str = DEMO_PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def csrf_headers(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("ai_sales_csrf")}
