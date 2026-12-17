# Code Review Security Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the two Critical review findings and all reported Important/Minor defects without weakening existing evidence, approval, suppression, or offline behavior.

**Architecture:** Add organization constraints at service and database boundaries, then coordinate contact/org sending with PostgreSQL advisory locks. Keep business changes in application services, preserve immutable evidence, and run concurrency acceptance on Linux PostgreSQL workers.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL advisory locks, Redis/RQ, React 19, TypeScript, pytest, Playwright.

## Global Constraints

- Default remains demo/mock/Mailpit, online connectors and real sending disabled.
- Every object read/write is organization-scoped; public organization routing uses a non-secret public UUID.
- No provider call is allowed after a completed unsubscribe response.
- Raw records, source facts, approvals, and audit remain immutable.
- Every bug fix starts with a failing test and ends with focused plus full verification.
- No optional Ollama, GLEIF, SEC, or real SMTP acceptance is added.

---

### Task 1: Organization Boundaries

**Files:**
- Modify: `backend/app/services/inbound/forms.py`, `backend/app/services/inbound/service.py`, `backend/app/models/{audit,auth,inbound}.py`, `backend/app/api/{public,public_rights}.py`, `backend/app/api/v1/audit.py`
- Create: `backend/migrations/versions/0007_org_boundaries.py`, `backend/tests/security/test_org_boundaries.py`

**Interfaces:**
- Produces: `append_audit(..., org_id: UUID | None = None)`, `Organization.public_id`, and published-slug uniqueness.
- Rules: source references must match the form organization; audit reads filter current organization; rights requests require `public_id`.

- [ ] **Step 1: Add failing cross-organization tests**

```python
def test_form_cannot_reference_other_org_source(client, db, admin_user, other_source):
    response = client.post("/api/v1/forms", json=form_payload(other_source.id))
    assert response.status_code == 404
    assert db.query(Company).filter_by(org_id=other_source.org_id).count() == 0


def test_audit_logs_are_organization_scoped(client, other_org_user, audited_object):
    login(client, "other-admin@example.invalid")
    response = client.get("/api/v1/audit-logs")
    assert response.status_code == 200
    assert str(audited_object.id) not in response.text
```

- [ ] **Step 2: Verify failures**

Run: `TEST_DATABASE_URL=sqlite+pysqlite:///:memory: uv run --extra dev pytest tests/security/test_org_boundaries.py -v`
Expected: cross-org source accepted and audit metadata visible before the fix.

- [ ] **Step 3: Implement service checks and migration**

```python
source = db.get(DataSource, values["source_id"])
if not source or source.org_id != actor.org_id:
    raise DomainError(404, "NOT_FOUND", "来源不存在")

if source.org_id != form.org_id:
    raise DomainError(409, "SOURCE_DISABLED", "表单与来源组织不一致")
```

- [ ] **Step 4: Verify focused and regression tests**

Run the focused test and then `TEST_DATABASE_URL=sqlite+pysqlite:///:memory: uv run --extra dev pytest`.
Expected: all pass; migration upgrade/downgrade runs in CI.

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "fix: enforce organization boundaries"
```

### Task 2: Send/Unsubscribe and Frequency Concurrency

**Files:**
- Modify: `backend/app/services/outreach/service.py`, `backend/app/services/jobs/service.py`, `backend/tests/integration/test_outreach.py`
- Create: `backend/app/services/outreach/locks.py`, `backend/tests/integration/test_outreach_concurrency.py`

**Interfaces:**
- Produces: `acquire_send_locks(db, org_id, contact_point_id)`, `release_send_locks()`, and `schedule_send_retry()`.

- [ ] **Step 1: Add failing lock-order and recovery tests**

```python
def test_unsubscribe_waits_for_inflight_send(postgres_db, queued_task, blocking_provider):
    sender = start_send(queued_task, blocking_provider)
    unsubscribe_result = start_unsubscribe(queued_task.contact_point)
    assert unsubscribe_result.finished_after(provider_release)
    assert count_provider_calls_after(unsubscribe_result) == 0
```

- [ ] **Step 2: Verify current sending window fails**

Run: `uv run --extra dev pytest tests/integration/test_outreach_concurrency.py -v` in Linux CI.
Expected: unsubscribe can complete while another task remains eligible to call Provider.

- [ ] **Step 3: Implement ordered session-level advisory locks**

```python
connection.execute(text("SELECT pg_advisory_lock(hashtextextended(:key, 0))"), {"key": key})
# Order: org rate lock, then contact lock; release in reverse in finally.
```

- [ ] **Step 4: Verify same-contact, same-org, and unsubscribe races**

Run the real PostgreSQL worker suite and existing outreach tests.
Expected: one permitted send per lock domain, no send after unsubscribe completion.

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "fix: serialize sending and unsubscribe"
```

### Task 3: Eligibility and Prospecting Closure

**Files:**
- Modify: `backend/app/api/v1/contacts.py`, `backend/app/services/outreach/service.py`, `backend/app/services/prospecting/service.py`, `backend/app/schemas/inbound.py`, `frontend/src/pages/OutreachPage.tsx`
- Create: `backend/tests/integration/test_eligibility.py`

**Interfaces:**
- Produces: valid-until processing records, `POST /leads/{id}/bind-contact`, and atomic lead version updates.

- [ ] **Step 1: Add failing tests**

```python
def test_expired_processing_record_blocks_worker(expired_point):
    with pytest.raises(DomainError) as error:
        validate_eligibility(db, expired_point, "requested_followup")
    assert error.value.code == "CONTACT_INELIGIBLE"
```

- [ ] **Step 2: Verify failures for expiry, review API, binding, and lead races**

Run: `TEST_DATABASE_URL=sqlite+pysqlite:///:memory: uv run --extra dev pytest tests/integration/test_eligibility.py -v`
Expected: current static enum check passes incorrectly; review API raises AttributeError.

- [ ] **Step 3: Implement record checks, review UI, and atomic lead updates**

```python
record = db.scalar(
    select(ProcessingRecord).where(
        ProcessingRecord.subject_id == point.id,
        ProcessingRecord.purpose == purpose,
        ProcessingRecord.withdrawn_at.is_(None),
        ProcessingRecord.expires_at > utc_now(),
    )
)
```

- [ ] **Step 4: Verify focused tests and frontend build**

Run backend focused tests and `npm run build` in `frontend/`.
Expected: all pass, including imported-lead contact selection.

- [ ] **Step 5: Commit**

```bash
git add backend frontend && git commit -m "fix: make outreach eligibility executable"
```

### Task 4: Rights Execution and Retention

**Files:**
- Create: `backend/app/services/rights/service.py`, `backend/app/services/maintenance/retention.py`, `backend/tests/integration/test_rights_execution.py`, `backend/tests/integration/test_retention.py`
- Modify: `backend/app/models/rights.py`, `backend/app/api/v1/rights.py`, `backend/app/workers/{scheduler,queues}.py`, `frontend/src/pages/AdminPages.tsx`

**Interfaces:**
- Produces: `execute_rights_request()` and idempotent `cleanup_expired_records()`.

- [ ] **Step 1: Add failing tests proving actual side effects**

```python
def test_withdrawal_completion_withdraws_processing_and_suppresses(rights_request, point):
    complete_rights_request(db, rights_request, approver, "identity verified")
    assert point.outreach_eligibility == "blocked_permanently"
    assert point.processing_records[0].withdrawn_at is not None
```

- [ ] **Step 2: Verify current status-only completion fails**

Run the new tests and confirm missing execution services.

- [ ] **Step 3: Implement verified rights actions and retention cleanup**

```python
if request.request_type == "withdrawal":
    withdraw_processing_records(db, point)
    suppress_contact_point(db, point, "rights_withdrawal", actor.id)
```

- [ ] **Step 4: Verify repeated execution and cleanup idempotency**

Run focused tests twice against the same objects and full regression.
Expected: repeated completion conflicts and no duplicate suppression or deleted-file errors.

- [ ] **Step 5: Commit**

```bash
git add backend frontend && git commit -m "fix: execute rights and retention policies"
```

### Task 5: Public Safety, Production Settings, and UI Fixes

**Files:**
- Modify: `backend/app/config.py`, `backend/app/services/inbound/service.py`, `backend/app/main.py`, `backend/app/services/companies/service.py`, `backend/app/api/v1/forms.py`, `frontend/src/pages/{CompaniesPage,FormsPage,PublicPages,SourcesPage,OutreachPage}.tsx`, `Makefile`
- Create: `backend/tests/security/test_public_abuse.py`, `backend/tests/unit/test_production_config.py`, `frontend/e2e/roles.spec.ts`

**Interfaces:**
- Produces: atomic rate limiting, streaming request limit, production startup validation, type-correct form fields, and role-aware pages.

- [ ] **Step 1: Add failing tests**

```python
def test_production_rejects_default_secret():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production", session_cookie_secure=False)


def test_email_type_is_masked_with_custom_name(client, custom_email_form):
    assert "person@example.invalid" not in internal_submissions_response.text
```

- [ ] **Step 2: Verify each current defect fails**

Run focused unit/security tests and the new Playwright role tests.

- [ ] **Step 3: Implement minimal fixes and confirmation dialogs**

```python
if self.app_env == "production" and (
    self.secret_key == "development-only-change-me" or not self.session_cookie_secure
):
    raise ValueError("Production requires a random secret and secure cookies")
```

- [ ] **Step 4: Run security, role, responsive, and build checks**

Run backend full suite and `npm run test:e2e`; verify 375px and non-admin role flows.

- [ ] **Step 5: Commit**

```bash
git add backend frontend Makefile README.md && git commit -m "fix: close public abuse and role UI gaps"
```

### Task 6: Final Verification and Integration

**Files:**
- Modify: `docs/verification.md`, `README.md`, `AGENTS.md` if command behavior changes
- Verify: all prior test paths, `.github/workflows/ci.yml`, migrations

- [ ] **Step 1: Run local verification**

Run: `TEST_DATABASE_URL=sqlite+pysqlite:///:memory: uv run --extra dev pytest` and `npm run build`.
Expected: zero failures.

- [ ] **Step 2: Run fresh Linux verification**

Run: `make verify` through GitHub Actions on the final commit.
Expected: migrations, PostgreSQL concurrency, Playwright, Mailpit, capacity, backup, and restore all succeed.

- [ ] **Step 3: Record actual results and merge**

Update documentation with the final run, then fast-forward `main`, push, and verify the remote SHA.
