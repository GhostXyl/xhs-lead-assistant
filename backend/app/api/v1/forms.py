from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...errors import DomainError
from ...models import DataSource, FormDefinition, FormSubmission, ProcessingRecord, User
from ...schemas.inbound import FormCreate, FormUpdate
from ...security import mask_contact_value
from ...services.inbound.forms import create_form, publish_form, revise_form
from ..deps import get_current_user, require_csrf, require_roles

router = APIRouter(prefix="/forms", tags=["forms"])


def form_payload(form: FormDefinition) -> dict:
    return {
        "id": str(form.id),
        "source_id": str(form.source_id),
        "slug": form.slug,
        "name": form.name,
        "version": form.version,
        "revision": form.revision,
        "fields": form.fields,
        "notice_version": form.notice_version,
        "notice_text": form.notice_text,
        "status": form.status,
        "settings": form.settings,
        "public_url": f"/f/{form.slug}" if form.status == "published" else None,
    }


def find_form(db: Session, form_id: str, actor: User) -> FormDefinition:
    try:
        form = db.get(FormDefinition, UUID(form_id))
    except ValueError as error:
        raise DomainError(404, "NOT_FOUND", "表单不存在") from error
    if not form or form.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "表单不存在")
    return form


@router.get("")
def list_forms(db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    forms = db.scalars(
        select(FormDefinition).where(FormDefinition.org_id == actor.org_id).order_by(FormDefinition.created_at.desc())
    ).all()
    return {"items": [form_payload(form) for form in forms]}


@router.post("", status_code=201)
def create(payload: FormCreate, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("operator")(actor)
    source = db.get(DataSource, payload.source_id)
    if not source or source.org_id != actor.org_id:
        raise DomainError(404, "NOT_FOUND", "表单来源不存在")
    form = create_form(db, actor, payload.model_dump())
    db.commit()
    return form_payload(form)


@router.patch("/{form_id}")
def update(form_id: str, payload: FormUpdate, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("operator")(actor)
    form = find_form(db, form_id, actor)
    values = payload.model_dump(exclude={"revision"}, exclude_unset=True)
    revised = revise_form(db, form, actor, values, payload.revision)
    db.commit()
    return form_payload(revised)


@router.post("/{form_id}/publish")
def publish(form_id: str, db: Session = Depends(get_db), actor: User = Depends(require_csrf)):
    require_roles("operator")(actor)
    form = publish_form(db, find_form(db, form_id, actor), actor)
    db.commit()
    return form_payload(form)


@router.get("/{form_id}/submissions")
def submissions(form_id: str, db: Session = Depends(get_db), actor: User = Depends(get_current_user)):
    form = find_form(db, form_id, actor)
    records = db.scalars(
        select(FormSubmission).where(FormSubmission.form_id == form.id).order_by(FormSubmission.created_at.desc())
    ).all()
    items = []
    field_types = {field["name"]: field["type"] for field in form.fields}
    for record in records:
        values = {}
        for key, value in record.payload.get("values", {}).items():
            kind = field_types.get(key, key)
            if kind == "email" and value:
                values[key] = mask_contact_value("email", value)
            elif kind == "phone" and value:
                values[key] = "***"
            else:
                values[key] = value
        processing = db.get(ProcessingRecord, record.processing_record_id)
        items.append(
            {
                "id": str(record.id),
                "values": values,
                "consent": record.payload.get("consent", {}),
                "status": record.status,
                "created_at": record.created_at.isoformat(),
                "processing": {
                    "purpose": processing.purpose,
                    "basis_type": processing.basis_type,
                    "notice_version": processing.notice_version,
                    "notice_text_hash": processing.notice_text_hash,
                },
            }
        )
    return {"items": items}
