from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router as api_router
from .db import SessionLocal, init_db
from .errors import DomainError
from .seed import seed_local_data
from .webhook import router as webhook_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_local_data(db)
    yield


app = FastAPI(
    title="小红书客户触达与 AI 接待系统（本地 MVP）",
    version="0.1.0",
    description="仅实现授权渠道 Mock 闭环，不包含任何小红书官方接口臆测。",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(webhook_router)
app.include_router(api_router)


@app.get("/health")
def health():
    return {"status": "ok", "environment": "local", "provider": "mock"}


@app.exception_handler(DomainError)
def domain_error_handler(request: Request, error: DomainError):
    return JSONResponse(status_code=error.status_code, content={"detail": {"code": error.code, "message": error.message}})


@app.exception_handler(RequestValidationError)
def validation_error_handler(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": {"code": "validation_error", "errors": error.errors()}})
