from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import DomainError
from ..models import FormDefinition, Organization
from ..schemas.inbound import PublicSubmissionRequest
from ..services.inbound.service import submit_form

router = APIRouter(prefix="/api/public/v1/forms", tags=["public-forms"])


def published_form(db: Session, slug: str) -> FormDefinition:
    form = db.scalar(
        select(FormDefinition)
        .where(FormDefinition.slug == slug, FormDefinition.status == "published")
        .order_by(FormDefinition.version.desc())
        .limit(1)
    )
    if not form:
        raise DomainError(404, "NOT_FOUND", "表单不可用")
    return form


async def body_limit(request: Request) -> None:
    limit = get_settings().public_body_max_bytes
    content_length = request.headers.get("Content-Length")
    if content_length and int(content_length) > limit:
        raise DomainError(413, "PAYLOAD_TOO_LARGE", "请求体超过大小限制")
    body = await request.body()
    if len(body) > limit:
        raise DomainError(413, "PAYLOAD_TOO_LARGE", "请求体超过大小限制")


@router.get("/{slug}")
def get_form(slug: str, db: Session = Depends(get_db)):
    form = published_form(db, slug)
    organization = db.get(Organization, form.org_id)
    return {
        "name": form.name,
        "slug": form.slug,
        "version": form.version,
        "fields": form.fields,
        "notice_version": form.notice_version,
        "notice_text": form.notice_text,
        "success_message": form.settings["success_message"],
        "rights_url": f"/rights?org={organization.public_id}",
    }


@router.post("/{slug}/submissions", status_code=202, dependencies=[Depends(body_limit)])
def submit(
    slug: str,
    payload: PublicSubmissionRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    if payload.website:
        return {"status": "accepted", "message": "已收到您的提交"}
    form = published_form(db, slug)
    submit_form(
        db,
        form,
        payload.values,
        payload.consent,
        payload.notice_version,
        payload.dedupe_key,
        request.client.host if request.client else "unknown",
    )
    db.commit()
    return {"status": "accepted", "message": "已收到您的提交"}
