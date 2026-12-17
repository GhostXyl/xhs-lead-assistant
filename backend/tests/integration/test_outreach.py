import os
import re
import subprocess
import sys
from datetime import UTC, timedelta
from pathlib import Path
from uuid import UUID

import httpx
import pytest
import redis

from app.errors import DomainError
from app.models import (
    AIRun,
    BackgroundJob,
    Company,
    Contact,
    ContactPoint,
    EvidenceItem,
    Lead,
    OutreachApproval,
    OutreachTask,
    ProcessingRecord,
    SendAttempt,
    SuppressionEntry,
    utc_now,
)
from app.providers.mail.base import MailResult
from app.security import contact_value_hash, encrypt_contact_value, normalize_email
from app.services.jobs.service import dispatch_outbox_once, enqueue_background_job
from app.services.outreach.service import (
    compute_content_hash,
    enqueue_task,
    send_task,
    suppress_contact_point,
)
from app.workers.jobs import execute_job
from tests.conftest import DATABASE_URL, IS_SQLITE, TestingSessionLocal, csrf_headers, login


class FakeMailProvider:
    def __init__(self):
        self.messages = []

    def send(self, message):
        self.messages.append(message)
        return MailResult(provider_message_id=message["Message-ID"])


@pytest.fixture
def outreach_context(db, admin_user, source, organization):
    evidence = EvidenceItem(
        org_id=organization.id,
        source_id=source.id,
        sha256="a" * 64,
        media_type="application/json",
        excerpt="合成主动询价证据",
    )
    db.add(evidence)
    db.flush()
    company = Company(
        org_id=organization.id,
        legal_name="云川智造示例有限公司",
        normalized_name="云川智造示例",
        country_code="CN",
    )
    db.add(company)
    db.flush()
    contact = Contact(org_id=organization.id, company_id=company.id, full_name="示例联系人", source_kind="own_form")
    db.add(contact)
    db.flush()
    email = normalize_email("prospect@example.invalid")
    point = ContactPoint(
        org_id=organization.id,
        contact_id=contact.id,
        kind="email",
        value_ciphertext=encrypt_contact_value(email),
        value_hash=contact_value_hash("email", email),
        outreach_eligibility="eligible_for_requested_followup",
    )
    db.add(point)
    db.flush()
    db.add(
        ProcessingRecord(
            org_id=organization.id,
            subject_type="contact_point",
            subject_id=point.id,
            purpose="requested_followup",
            basis_type="active_request",
            notice_version="synthetic-notice-v1",
            notice_text_hash="a" * 64,
            evidence_id=evidence.id,
            expires_at=utc_now() + timedelta(days=30),
        )
    )
    lead = Lead(
        org_id=organization.id,
        company_id=company.id,
        primary_contact_id=contact.id,
        origin="inbound",
        status="qualified",
        qualified_by=admin_user.id,
        qualified_at=utc_now(),
    )
    db.add(lead)
    db.commit()
    return {"evidence": evidence, "company": company, "contact": contact, "point": point, "lead": lead}


def test_draft_approval_edit_enqueue_and_local_send(client, admin_user, outreach_context, db):
    login(client)
    created = client.post(
        "/api/v1/outreach/drafts",
        json={
            "lead_id": str(outreach_context["lead"].id),
            "contact_point_id": str(outreach_context["point"].id),
            "purpose": "requested_followup",
            "template_version": "followup_v1",
            "provider": None,
        },
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-draft-001"},
    )
    assert created.status_code == 202, created.text
    execute_job(created.json()["job_id"], session_factory=TestingSessionLocal)
    task = db.get(OutreachTask, UUID(created.json()["task_id"]))
    assert task.status == "draft"
    ai_run = db.get(AIRun, task.ai_run_id)
    assert ai_run.generator_label == "测试生成器"

    reviewed = client.post(
        f"/api/v1/outreach/tasks/{task.id}/submit-review",
        json={"version": task.version},
        headers=csrf_headers(client),
    )
    assert reviewed.status_code == 200, reviewed.text
    approved = client.post(
        f"/api/v1/outreach/tasks/{task.id}/approve",
        json={"version": reviewed.json()["version"], "content_sha256": reviewed.json()["content_sha256"]},
        headers=csrf_headers(client),
    )
    assert approved.status_code == 200, approved.text

    edited = client.patch(
        f"/api/v1/outreach/tasks/{task.id}",
        json={"version": approved.json()["version"], "body_text": "人工编辑后的合成回复"},
        headers=csrf_headers(client),
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "draft"
    blocked = client.post(
        f"/api/v1/outreach/tasks/{task.id}/enqueue",
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-send-blocked"},
    )
    assert blocked.status_code == 409

    reviewed_again = client.post(
        f"/api/v1/outreach/tasks/{task.id}/submit-review",
        json={"version": edited.json()["version"]},
        headers=csrf_headers(client),
    )
    client.post(
        f"/api/v1/outreach/tasks/{task.id}/approve",
        json={
            "version": reviewed_again.json()["version"],
            "content_sha256": reviewed_again.json()["content_sha256"],
        },
        headers=csrf_headers(client),
    )
    queued = client.post(
        f"/api/v1/outreach/tasks/{task.id}/enqueue",
        headers={**csrf_headers(client), "Idempotency-Key": "synthetic-send-001"},
    )
    assert queued.status_code == 202, queued.text
    provider = FakeMailProvider()
    execute_job(queued.json()["job_id"], session_factory=TestingSessionLocal, mail_provider=provider)

    db.expire_all()
    task = db.get(OutreachTask, task.id)
    assert task.status == "sent"
    assert len(provider.messages) == 1
    assert "List-Unsubscribe" in provider.messages[0]
    execute_job(queued.json()["job_id"], session_factory=TestingSessionLocal, mail_provider=provider)
    assert len(provider.messages) == 1

    token = re.search(r"token=([^\s>]+)", provider.messages[0].get_content()).group(1)
    first_unsubscribe = client.post("/api/public/v1/unsubscribe", json={"token": token})
    second_unsubscribe = client.post("/api/public/v1/unsubscribe", json={"token": token})
    assert first_unsubscribe.status_code == second_unsubscribe.status_code == 200
    assert db.query(SuppressionEntry).filter_by(active=True).count() == 1


def test_suppression_after_enqueue_blocks_provider(db, admin_user, outreach_context):
    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="合成回复",
        body_text="人工审核后的回复",
        status="approved",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=admin_user.id,
            action="approve",
            content_sha256=task.content_sha256,
        )
    )
    enqueue_task(db, task, admin_user, "synthetic-suppression-send")
    db.commit()
    suppress_contact_point(db, point, "explicit_opt_out", admin_user.id)
    db.commit()
    provider = FakeMailProvider()

    result = send_task(task.id, session_factory=TestingSessionLocal, mail_provider=provider)

    assert result["status"] == "suppressed"
    assert not provider.messages
    db.expire_all()
    assert db.get(OutreachTask, task.id).status == "suppressed"


@pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Real RQ workers and Mailpit run in Linux CI")
def test_real_workers_deliver_one_mailpit_message_and_unsubscribe(client, db, admin_user, outreach_context):
    mailpit_api = "http://localhost:8025/api/v1"
    httpx.delete(f"{mailpit_api}/messages", timeout=10)
    redis_url = "redis://localhost:6379/15"
    redis_client = redis.Redis.from_url(redis_url)
    redis_client.flushdb()
    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="真实 Mailpit 合成测试",
        body_text="人工审核后的合成回复",
        status="approved",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=admin_user.id,
            action="approve",
            content_sha256=task.content_sha256,
        )
    )
    enqueue_task(db, task, admin_user, "real-mailpit-send")
    enqueue_background_job(
        db,
        "send",
        f"send:{task.id}:duplicate-worker",
        {"task_id": str(task.id)},
        "outreach",
        org_id=task.org_id,
    )
    db.commit()
    assert (
        dispatch_outbox_once(
            session_factory=TestingSessionLocal,
            redis_url=redis_url,
            queue_prefix="test_",
        )
        == 2
    )
    environment = os.environ.copy()
    environment.update(
        {
            "DATABASE_URL": DATABASE_URL,
            "REDIS_URL": redis_url,
            "QUEUE_PREFIX": "test_",
            "MAIL_PROVIDER": "mailpit",
            "SMTP_HOST": "localhost",
            "SMTP_PORT": "1025",
            "APP_BASE_URL": "http://localhost:5173",
            "ENABLE_REAL_SENDING": "false",
        }
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "app.workers.worker", "--burst"],
            cwd=Path(__file__).resolve().parents[2],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    results = [process.communicate(timeout=120) + (process.returncode,) for process in processes]
    assert all(returncode == 0 for _, _, returncode in results), results

    db.expire_all()
    assert db.get(OutreachTask, task.id).status == "sent"
    assert db.query(SendAttempt).filter_by(task_id=task.id, status="succeeded").count() == 1
    assert db.query(BackgroundJob).filter_by(job_type="send", status="completed").count() == 2
    response = httpx.get(f"{mailpit_api}/messages", timeout=10)
    response.raise_for_status()
    messages = response.json()
    assert messages["total"] == 1, messages
    summary = messages["messages"][0]
    assert summary["Subject"] == task.subject
    detail = httpx.get(f"{mailpit_api}/message/{summary['ID']}", timeout=10).json()
    assert detail["To"][0]["Address"] == "prospect@example.invalid"
    token = re.search(r"token=([^\s>]+)", detail["Text"]).group(1)
    assert client.post("/api/public/v1/unsubscribe", json={"token": token}).status_code == 200
    assert client.post("/api/public/v1/unsubscribe", json={"token": token}).status_code == 200
    assert db.query(SuppressionEntry).filter_by(active=True).count() == 1
    redis_client.flushdb()
    httpx.delete(f"{mailpit_api}/messages", timeout=10)


def test_disqualifying_lead_cancels_unsent_tasks(db, admin_user, outreach_context):
    from app.services.prospecting.service import change_lead_state

    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="待取消任务",
        body_text="合成正文",
        status="queued",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.commit()

    change_lead_state(db, outreach_context["lead"], admin_user, "disqualify", "线索不再合格", 1)

    assert task.status == "cancelled"


def test_global_daily_limit_blocks_mail_provider(db, admin_user, outreach_context, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "outreach_daily_limit", 0)
    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="频控测试",
        body_text="合成正文",
        status="queued",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=admin_user.id,
            action="approve",
            content_sha256=task.content_sha256,
        )
    )
    db.commit()
    provider = FakeMailProvider()

    result = send_task(task.id, session_factory=TestingSessionLocal, mail_provider=provider)

    assert result["status"] == "retry_scheduled"
    assert result["scheduled_at"]
    assert not provider.messages
    db.refresh(task)
    assert task.status == "queued"
    from app.models import OutboxEvent

    event_time = db.query(OutboxEvent).order_by(OutboxEvent.created_at.desc()).first().available_at
    if event_time.tzinfo is None:
        event_time = event_time.replace(tzinfo=UTC)
    assert event_time > utc_now()


def test_unknown_send_result_requires_explicit_manual_recovery(client, db, admin_user, outreach_context):
    from app.services.outreach.recovery import mark_stale_sending

    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="未知结果恢复",
        body_text="合成正文",
        status="sending",
        approved_by=admin_user.id,
        approved_at=utc_now(),
        updated_at=utc_now() - timedelta(minutes=10),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(
            task_id=task.id,
            actor_id=admin_user.id,
            action="approve",
            content_sha256=task.content_sha256,
        )
    )
    db.commit()

    assert mark_stale_sending(db) == 1
    assert task.last_error == "MAIL_UNKNOWN_RESULT"
    db.commit()
    login(client)
    response = client.post(
        f"/api/v1/outreach/tasks/{task.id}/recover",
        json={"version": task.version, "provider_outcome": "not_delivered", "reason": "已核对 Mailpit 无邮件"},
        headers=csrf_headers(client),
    )

    assert response.status_code == 202, response.text
    db.refresh(task)
    assert task.status == "queued"


@pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Advisory lock concurrency requires PostgreSQL")
def test_different_tasks_same_recipient_are_serialized_with_unsubscribe(db, admin_user, outreach_context):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    point = outreach_context["point"]
    tasks = []
    for index in range(2):
        task = OutreachTask(
            org_id=point.org_id,
            lead_id=outreach_context["lead"].id,
            contact_point_id=point.id,
            created_by=admin_user.id,
            purpose="requested_followup",
            template_version="followup_v1",
            subject=f"同联系点竞争 {index}",
            body_text="合成正文",
            status="queued",
            approved_by=admin_user.id,
            approved_at=utc_now(),
        )
        task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
        db.add(task)
        db.flush()
        db.add(
            OutreachApproval(
                task_id=task.id,
                actor_id=admin_user.id,
                action="approve",
                content_sha256=task.content_sha256,
            )
        )
        tasks.append(task)
    db.commit()

    class BlockingProvider:
        def __init__(self):
            self.active = 0
            self.max_active = 0
            self.calls = []
            self.entered = threading.Event()
            self.release = threading.Event()
            self.lock = threading.Lock()

        def send(self, message):
            with self.lock:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
                self.calls.append(time.monotonic())
            self.entered.set()
            self.release.wait(5)
            with self.lock:
                self.active -= 1
            return MailResult(provider_message_id=message["Message-ID"])

    provider = BlockingProvider()
    suppression_completed = []
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(send_task, task.id, TestingSessionLocal, provider) for task in tasks]
        assert provider.entered.wait(5)

        def suppress():
            from app.services.outreach.service import suppress_contact_point

            with TestingSessionLocal() as session:
                current = session.get(ContactPoint, point.id)
                suppress_contact_point(session, current, "concurrent_opt_out", admin_user.id)
                session.commit()
                suppression_completed.append(time.monotonic())

        suppression = executor.submit(suppress)
        time.sleep(0.1)
        provider.release.set()
        for future in [suppression, *futures]:
            future.result(timeout=15)

    assert provider.max_active == 1
    assert len(provider.calls) <= 1
    assert all(call < suppression_completed[0] for call in provider.calls)


def test_temporary_retry_uses_stable_message_id(db, admin_user, outreach_context):
    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="稳定 Message-ID",
        body_text="合成正文",
        status="queued",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(task_id=task.id, actor_id=admin_user.id, action="approve", content_sha256=task.content_sha256)
    )
    db.commit()

    class TemporaryOnceProvider:
        def __init__(self):
            self.ids = []

        def send(self, message):
            self.ids.append(message["Message-ID"])
            if len(self.ids) == 1:
                raise DomainError(503, "MAIL_TEMPORARY_FAILURE", "合成临时故障")
            return MailResult(provider_message_id=message["Message-ID"])

    provider = TemporaryOnceProvider()
    first = send_task(task.id, session_factory=TestingSessionLocal, mail_provider=provider)
    assert first["status"] == "retry_scheduled"
    task.scheduled_at = utc_now() - timedelta(seconds=1)
    db.commit()
    second = send_task(task.id, session_factory=TestingSessionLocal, mail_provider=provider)

    assert second["status"] == "sent"
    assert provider.ids[0] == provider.ids[1]


@pytest.mark.skipif(IS_SQLITE or os.name == "nt", reason="Lead/send lock ordering requires PostgreSQL")
def test_disqualify_waits_for_inflight_send(db, admin_user, outreach_context):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    point = outreach_context["point"]
    task = OutreachTask(
        org_id=point.org_id,
        lead_id=outreach_context["lead"].id,
        contact_point_id=point.id,
        created_by=admin_user.id,
        purpose="requested_followup",
        template_version="followup_v1",
        subject="驳回与发送锁",
        body_text="合成正文",
        status="queued",
        approved_by=admin_user.id,
        approved_at=utc_now(),
    )
    task.content_sha256 = compute_content_hash(task.subject, task.body_text, point.id, task.purpose)
    db.add(task)
    db.flush()
    db.add(
        OutreachApproval(task_id=task.id, actor_id=admin_user.id, action="approve", content_sha256=task.content_sha256)
    )
    db.commit()

    class BlockingProvider:
        def __init__(self):
            self.entered = threading.Event()
            self.release = threading.Event()
            self.finished = 0

        def send(self, message):
            self.entered.set()
            self.release.wait(5)
            self.finished = time.monotonic()
            return MailResult(provider_message_id=message["Message-ID"])

    provider = BlockingProvider()
    disqualified_at = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        sending = executor.submit(send_task, task.id, TestingSessionLocal, provider)
        assert provider.entered.wait(5)

        def disqualify():
            from app.services.prospecting.service import change_lead_state

            with TestingSessionLocal() as session:
                lead = session.get(Lead, outreach_context["lead"].id)
                change_lead_state(session, lead, admin_user, "disqualify", "发送中驳回测试", 1)
                session.commit()
                disqualified_at.append(time.monotonic())

        disqualifying = executor.submit(disqualify)
        time.sleep(0.1)
        provider.release.set()
        sending.result(timeout=15)
        disqualifying.result(timeout=15)

    assert disqualified_at[0] >= provider.finished
