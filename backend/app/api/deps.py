import secrets
from datetime import UTC

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import DomainError
from ..models import Organization, SessionToken, User, utc_now
from ..security import token_digest


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw_token = request.cookies.get("ai_sales_session")
    if not raw_token:
        raise DomainError(401, "UNAUTHENTICATED", "请先登录")
    session = db.scalar(
        select(SessionToken).where(
            SessionToken.token_hash == token_digest(raw_token),
            SessionToken.revoked_at.is_(None),
        )
    )
    if not session:
        raise DomainError(401, "UNAUTHENTICATED", "会话无效或已过期")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= utc_now():
        raise DomainError(401, "SESSION_EXPIRED", "会话已过期")
    user = db.get(User, session.user_id)
    organization = db.get(Organization, user.org_id) if user else None
    if not user or user.status != "active" or not organization or organization.status != "active":
        raise DomainError(401, "UNAUTHENTICATED", "用户或组织不可用")
    request.state.session = session
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role != "admin" and user.role not in roles:
            raise DomainError(403, "FORBIDDEN", "当前角色无权执行此操作")
        return user

    return dependency


def require_csrf(request: Request, user: User = Depends(get_current_user)) -> User:
    header_token = request.headers.get("X-CSRF-Token")
    cookie_token = request.cookies.get("ai_sales_csrf")
    session = request.state.session
    valid = header_token and cookie_token and secrets.compare_digest(header_token, cookie_token)
    if not valid or not secrets.compare_digest(token_digest(header_token), session.csrf_hash):
        raise DomainError(403, "CSRF_INVALID", "CSRF 校验失败")
    return user
