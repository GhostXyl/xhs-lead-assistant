from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...errors import DomainError
from ...models import LoginAttempt, Organization, SessionToken, User
from ...security import generate_token, hash_password, safe_identifier_hash, verify_password
from ..audit.service import append_audit

DUMMY_PASSWORD_HASH = hash_password("synthetic-dummy-password")


@dataclass
class AuthenticatedSession:
    user: User
    session: SessionToken
    token: str
    csrf_token: str


def record_attempt(db: Session, identifier_hash: str, ip_hash: str, successful: bool) -> None:
    db.add(LoginAttempt(identifier_hash=identifier_hash, ip_hash=ip_hash, successful=successful))


def authenticate(db: Session, email: str, password: str, ip_address: str) -> AuthenticatedSession:
    normalized = email.strip().lower()
    identifier_hash = safe_identifier_hash(normalized)
    ip_hash = safe_identifier_hash(ip_address)
    since = datetime.now(UTC) - timedelta(minutes=15)
    failures = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.identifier_hash == identifier_hash,
            LoginAttempt.ip_hash == ip_hash,
            LoginAttempt.successful.is_(False),
            LoginAttempt.attempted_at >= since,
        )
    )
    if failures >= 5:
        record_attempt(db, identifier_hash, ip_hash, False)
        db.commit()
        raise DomainError(429, "RATE_LIMITED", "登录尝试过于频繁，请稍后重试")

    user = db.scalar(
        select(User)
        .join(Organization, User.org_id == Organization.id)
        .where(User.email == normalized, User.status == "active", Organization.status == "active")
    )
    password_valid = verify_password(password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if not user or not password_valid:
        record_attempt(db, identifier_hash, ip_hash, False)
        append_audit(
            db,
            user.id if user else None,
            "auth.login_failed",
            "authentication",
            user.id if user else identifier_hash,
            metadata_safe={"identifier_hash": identifier_hash, "ip_hash": ip_hash},
        )
        db.commit()
        raise DomainError(401, "UNAUTHENTICATED", "邮箱或密码不正确")

    token, token_hash = generate_token()
    csrf_token, csrf_hash = generate_token()
    session = SessionToken(
        user_id=user.id,
        token_hash=token_hash,
        csrf_hash=csrf_hash,
        expires_at=datetime.now(UTC) + timedelta(hours=24),
    )
    db.add(session)
    db.flush()
    record_attempt(db, identifier_hash, ip_hash, True)
    append_audit(
        db,
        user.id,
        "auth.login",
        "session",
        session.id,
        after={"created": True},
        metadata_safe={"identifier_hash": identifier_hash},
    )
    db.commit()
    return AuthenticatedSession(user, session, token, csrf_token)


def create_local_user(db: Session, organization_id, email: str, password: str, role: str) -> User:
    normalized = email.strip().lower()
    existing = db.scalar(select(User).where(User.org_id == organization_id, User.email == normalized))
    if existing:
        raise DomainError(409, "USER_EXISTS", "该邮箱已存在")
    user = User(
        org_id=organization_id,
        email=normalized,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.flush()
    return user
