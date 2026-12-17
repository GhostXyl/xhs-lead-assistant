import re

from sqlalchemy import func, select

from ...errors import DomainError
from ...models import FormDefinition, User, utc_now
from ..audit.service import append_audit

FIELD_TYPES = {"text", "email", "phone", "company", "textarea", "select", "multiselect", "checkbox"}
NOTICE_TERMS = ("处理者", "联系方式", "处理目的", "处理方式", "保存期限", "权利")


def validate_form_definition(fields: list, notice_text: str, settings: dict) -> None:
    if not fields:
        raise DomainError(422, "VALIDATION_ERROR", "表单至少需要一个字段")
    names = set()
    for field in fields:
        name = field.get("name", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,49}", name) or name in names:
            raise DomainError(422, "VALIDATION_ERROR", "表单字段名称无效或重复")
        if field.get("type") not in FIELD_TYPES or not field.get("label"):
            raise DomainError(422, "VALIDATION_ERROR", "表单字段类型或标签无效")
        if field["type"] in {"select", "multiselect"}:
            options = field.get("options")
            if (
                not isinstance(options, list)
                or not options
                or len(options) > 100
                or any(not isinstance(option, str) or not option.strip() or len(option) > 100 for option in options)
                or len(set(options)) != len(options)
            ):
                raise DomainError(422, "VALIDATION_ERROR", "单选／多选字段需要非空且唯一的字符串选项")
        names.add(name)
    if len(notice_text) < 80 or any(term not in notice_text for term in NOTICE_TERMS):
        raise DomainError(422, "VALIDATION_ERROR", "告知文本缺少必要内容")
    if not settings.get("success_message"):
        raise DomainError(422, "VALIDATION_ERROR", "必须配置提交成功提示")


def require_source_org(db, source_id, org_id):
    from ...models import DataSource

    source = db.get(DataSource, source_id)
    if not source or source.org_id != org_id:
        raise DomainError(404, "NOT_FOUND", "来源不存在")
    return source


def create_form(db, actor: User, values: dict) -> FormDefinition:
    require_source_org(db, values["source_id"], actor.org_id)
    validate_form_definition(values["fields"], values["notice_text"], values["settings"])
    version = (
        db.scalar(
            select(func.max(FormDefinition.version)).where(
                FormDefinition.org_id == actor.org_id, FormDefinition.slug == values["slug"]
            )
        )
        or 0
    )
    form = FormDefinition(org_id=actor.org_id, created_by=actor.id, version=version + 1, **values)
    db.add(form)
    db.flush()
    append_audit(db, actor.id, "form.create", "form", form.id, after={"version": form.version})
    return form


def publish_form(db, form: FormDefinition, actor: User) -> FormDefinition:
    if form.status != "draft":
        raise DomainError(409, "INVALID_STATE_TRANSITION", "表单已发布")
    require_source_org(db, form.source_id, form.org_id)
    conflicting = db.scalars(
        select(FormDefinition).where(
            FormDefinition.slug == form.slug,
            FormDefinition.status == "published",
            FormDefinition.id != form.id,
        )
    ).all()
    if any(previous.org_id != form.org_id for previous in conflicting):
        raise DomainError(409, "SLUG_UNAVAILABLE", "公开表单地址已被其他组织使用")
    for previous in conflicting:
        previous.status = "superseded"
        append_audit(
            db,
            actor.id,
            "form.supersede",
            "form",
            previous.id,
            after={"superseded_by": str(form.id)},
            org_id=form.org_id,
        )
    db.flush()
    validate_form_definition(form.fields, form.notice_text, form.settings)
    form.status = "published"
    form.published_at = utc_now()
    append_audit(db, actor.id, "form.publish", "form", form.id, after={"version": form.version})
    return form


def revise_form(db, form: FormDefinition, actor: User, values: dict, revision: int) -> FormDefinition:
    if form.revision != revision:
        raise DomainError(409, "VERSION_CONFLICT", "表单版本已变化")
    require_source_org(db, values.get("source_id", form.source_id), form.org_id)
    if form.status == "published":
        revised = FormDefinition(
            org_id=form.org_id,
            source_id=values.get("source_id", form.source_id),
            slug=form.slug,
            name=values.get("name", form.name),
            version=form.version + 1,
            revision=1,
            fields=values.get("fields", form.fields),
            notice_version=values.get("notice_version", form.notice_version),
            notice_text=values.get("notice_text", form.notice_text),
            settings=values.get("settings", form.settings),
            parent_id=form.id,
            created_by=actor.id,
        )
        db.add(revised)
        db.flush()
        append_audit(db, actor.id, "form.revise", "form", revised.id, after={"version": revised.version})
        return revised
    for field, value in values.items():
        if field not in {"id", "org_id", "version", "revision", "status"} and hasattr(form, field):
            setattr(form, field, value)
    form.revision += 1
    return form
