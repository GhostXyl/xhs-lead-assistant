from fastapi import APIRouter

from .audit import router as audit_router
from .auth import router as auth_router
from .companies import router as companies_router
from .contacts import router as contacts_router
from .dashboard import router as dashboard_router
from .exports import router as exports_router
from .forms import router as forms_router
from .icp_rules import router as icp_rules_router
from .imports import router as imports_router
from .jobs import router as jobs_router
from .leads import router as leads_router
from .outreach import ai_router
from .outreach import router as outreach_router
from .rights import router as rights_router
from .settings import router as settings_router
from .sources import router as sources_router
from .suppressions import router as suppressions_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(sources_router)
router.include_router(imports_router)
router.include_router(companies_router)
router.include_router(contacts_router)
router.include_router(forms_router)
router.include_router(exports_router)
router.include_router(leads_router)
router.include_router(icp_rules_router)
router.include_router(outreach_router)
router.include_router(ai_router)
router.include_router(suppressions_router)
router.include_router(jobs_router)
router.include_router(audit_router)
router.include_router(dashboard_router)
router.include_router(settings_router)
router.include_router(rights_router)
