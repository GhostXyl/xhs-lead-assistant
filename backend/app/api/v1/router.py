from fastapi import APIRouter

from .audit import router as audit_router
from .auth import router as auth_router
from .imports import router as imports_router
from .jobs import router as jobs_router
from .sources import router as sources_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(sources_router)
router.include_router(imports_router)
router.include_router(jobs_router)
router.include_router(audit_router)
