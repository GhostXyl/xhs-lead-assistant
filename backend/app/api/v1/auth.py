from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ...config import get_settings
from ...db import get_db
from ...models import User
from ...schemas.auth import LoginRequest, UserCreate
from ...services.audit.service import append_audit
from ...services.auth.service import authenticate, create_local_user
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/auth", tags=["auth"])


def user_payload(user: User) -> dict:
    return {
        "id": str(user.id),
        "org_id": str(user.org_id),
        "email": user.email,
        "role": user.role,
        "status": user.status,
        "version": user.version,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    result = authenticate(db, payload.email, payload.password, request.client.host if request.client else "unknown")
    settings = get_settings()
    response = JSONResponse(user_payload(result.user))
    cookie_options = {
        "max_age": 24 * 60 * 60,
        "path": "/",
        "samesite": "lax",
        "secure": settings.session_cookie_secure,
    }
    response.set_cookie("ai_sales_session", result.token, httponly=True, **cookie_options)
    response.set_cookie("ai_sales_csrf", result.csrf_token, httponly=False, **cookie_options)
    return response


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    session = request.state.session
    session.revoked_at = request.state.request_time
    append_audit(db, user.id, "auth.logout", "session", session.id, before={"active": True}, after={"active": False})
    db.commit()
    response = JSONResponse({"success": True})
    response.delete_cookie("ai_sales_session", path="/")
    response.delete_cookie("ai_sales_csrf", path="/")
    return response


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_payload(user)


@router.post("/users", status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_csrf),
):
    require_roles("admin")(actor)
    user = create_local_user(db, actor.org_id, payload.email, payload.password, payload.role)
    append_audit(db, actor.id, "user.create", "user", user.id, after={"role": user.role, "status": user.status})
    db.commit()
    return user_payload(user)
