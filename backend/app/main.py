from uuid import uuid4

import redis
from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.public import router as public_router
from .api.public_outreach import router as public_outreach_router
from .api.public_rights import router as public_rights_router
from .api.v1.router import router as api_router
from .config import get_settings
from .db import get_db
from .errors import DomainError, request_id_context
from .middleware import PublicBodyLimitMiddleware
from .models import utc_now

settings = get_settings()
is_production = settings.app_env == "production"
app = FastAPI(
    title="AI Sales API",
    version="0.1.0",
    description="Offline-first unified customer pool with evidence and human-approved outreach.",
    docs_url=None if is_production else "/docs",
    redoc_url=None,
    openapi_url=None if is_production else "/openapi.json",
)
app.add_middleware(PublicBodyLimitMiddleware, limit=settings.public_body_max_bytes)
app.include_router(api_router)
app.include_router(public_router)
app.include_router(public_outreach_router)
app.include_router(public_rights_router)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = f"req_{uuid4().hex}"
    request.state.request_id = request_id
    request.state.request_time = utc_now()
    token = request_id_context.set(request_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        request_id_context.reset(token)


def error_payload(request: Request, code: str, message: str, details=None) -> dict:
    error = {
        "code": code,
        "message": message,
        "request_id": getattr(request.state, "request_id", "system"),
    }
    if details is not None:
        error["details"] = details
    return {"error": error}


@app.exception_handler(DomainError)
def domain_error_handler(request: Request, error: DomainError):
    return JSONResponse(
        status_code=error.status_code,
        content=error_payload(request, error.code, error.message, error.details),
    )


@app.exception_handler(RequestValidationError)
def validation_error_handler(request: Request, error: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=error_payload(request, "VALIDATION_ERROR", "请求参数校验失败", jsonable_encoder(error.errors())),
    )


@app.exception_handler(StarletteHTTPException)
def http_error_handler(request: Request, error: StarletteHTTPException):
    codes = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}
    return JSONResponse(
        status_code=error.status_code,
        content=error_payload(request, codes.get(error.status_code, "HTTP_ERROR"), str(error.detail)),
    )


@app.get("/health/live")
def live():
    return {"status": "ok", "environment": settings.app_env}


@app.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise DomainError(503, "DATABASE_UNAVAILABLE", "数据库未就绪") from error
    try:
        redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping()
    except RedisError as error:
        raise DomainError(503, "QUEUE_UNAVAILABLE", "队列未就绪") from error
    return {"status": "ready", "database": "ready", "queue": "ready"}
