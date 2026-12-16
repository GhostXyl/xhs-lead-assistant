# AI Sales MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and verify the offline-first unified customer pool, prospecting, inbound, and human-approved local email outreach system specified in `docs/architecture.md`.

**Architecture:** Replace the unrelated XHS MVP at the repository root with a modular FastAPI monolith, PostgreSQL/Alembic persistence, Redis/RQ workers with a transactional outbox, and a React/TypeScript SPA. All default demonstrations use synthetic fixtures, the deterministic test generator, and Mailpit; GitHub Actions supplies the Linux runtime required for real-worker and browser acceptance on the current Windows host.

**Tech Stack:** Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, PostgreSQL 16, Redis 7, RQ, Mailpit, React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui patterns, pytest, Playwright.

## Global Constraints

- Default configuration is `APP_ENV=development`, `DATA_MODE=demo`, `AI_PROVIDER=mock`, `MAIL_PROVIDER=mailpit`, `ONLINE_CONNECTORS_ENABLED=false`, `ENABLE_REAL_SENDING=false`.
- Never read, print, or commit a real `.env`, credentials, customer files, session tokens, or SMTP responses.
- No crawler, CAPTCHA bypass, paid data service, cloud model call, automatic approval, or real sending is in the default path.
- PostgreSQL is the final integration database; SQLite may support isolated unit tests only and is never final constraint evidence.
- Native Windows is not accepted as the RQ worker runtime; real worker evidence comes from Docker/WSL2 or Linux CI.
- Every mutation requires server-side RBAC, organization scoping, CSRF where applicable, optimistic versioning, and append-only audit events.
- Public contacts default to `blocked_pending_review`; form consent is purpose-specific; worker re-checks approval, eligibility, suppression, frequency, and environment immediately before SMTP.
- Preserve immutable raw records, source evidence, content hashes, state history, and mock generator labels throughout API and UI.
- All visible controls call real API behavior; the UI works at 375px without page-level horizontal overflow.
- Execute stages 0—7 only. Ollama, GLEIF, SEC, and real SMTP remain optional and disabled.

---

### Task 1: Repository and Runtime Baseline (Stage 0)

**Files:**
- Create: `AGENTS.md`, `Makefile`, `compose.yaml`, `.env.example`, `.dockerignore`, `backend/alembic.ini`, `scripts/bootstrap.sh`, `scripts/dev.sh`, `scripts/wait_for_services.py`, `scripts/check_no_secrets.py`, `docs/adr/001-modular-monolith.md`, `docs/adr/002-offline-default.md`, `docs/adr/003-human-approval.md`
- Replace: `README.md`, `backend/pyproject.toml`, `frontend/package.json`, `frontend/vite.config.ts`, `.gitignore`
- Test: `backend/tests/unit/test_config.py`, `backend/tests/security/test_no_secrets.py`

**Interfaces:**
- Produces: `Settings` with validated default providers; `make setup|infra|migrate|seed-demo|dev|demo|test|e2e|verify|backup|restore` entry points; PostgreSQL/Redis/Mailpit loopback-only services.

- [ ] **Step 1: Write failing configuration and repository checks**

```python
def test_default_configuration_is_offline():
    settings = Settings(_env_file=None)
    assert settings.ai_provider == "mock"
    assert settings.mail_provider == "mailpit"
    assert settings.enable_real_sending is False
    assert settings.online_connectors_enabled is False


def test_real_sending_with_mailpit_is_rejected():
    with pytest.raises(ValueError):
        Settings(_env_file=None, mail_provider="mailpit", enable_real_sending=True)
```

- [ ] **Step 2: Run the tests and confirm the new package contract fails**

Run: `uv run --python 3.12 --project backend pytest backend/tests/unit/test_config.py -v`
Expected: collection failure because the replacement `app.config.Settings` is absent.

- [ ] **Step 3: Implement the baseline and validated settings**

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    data_mode: str = "demo"
    ai_provider: str = "mock"
    mail_provider: str = "mailpit"
    online_connectors_enabled: bool = False
    enable_real_sending: bool = False

    @model_validator(mode="after")
    def validate_provider_combination(self):
        if self.mail_provider == "mailpit" and self.enable_real_sending:
            raise ValueError("Mailpit cannot perform real sending")
        if self.app_env == "production" and self.mail_provider == "mailpit":
            raise ValueError("Mailpit is development-only")
        return self
```

- [ ] **Step 4: Verify imports, configuration, frontend build, and Compose syntax**

Run: `uv run --python 3.12 --project backend pytest backend/tests/unit backend/tests/security -v`
Run: `npm ci && npm run build` in `frontend/`
Run: `docker compose config --quiet` in Linux CI.
Expected: all executed checks exit 0; no secrets are printed.

- [ ] **Step 5: Commit the baseline**

```bash
git add AGENTS.md Makefile compose.yaml README.md backend frontend scripts docs fixtures .env.example .dockerignore .gitignore
git commit -m "chore: establish AI sales application baseline"
```

### Task 2: Persistence, Authentication, RBAC, and Audit (Stage 1)

**Files:**
- Create: `backend/migrations/env.py`, `backend/migrations/versions/0001_initial.py`, `backend/app/models/{base,auth,sources,jobs}.py`, `backend/app/api/deps.py`, `backend/app/api/v1/{router,auth}.py`, `backend/app/services/audit/service.py`, `backend/app/security.py`, `backend/app/errors.py`
- Replace: `backend/app/{main,config,db}.py`
- Test: `backend/tests/integration/test_auth.py`, `backend/tests/security/test_rbac.py`, `backend/tests/integration/test_migrations.py`

**Interfaces:**
- Produces: `get_current_user()`, `require_roles(*roles)`, `require_csrf()`, `append_audit(db, actor_id, action, object_type, object_id, before, after, metadata_safe)`; UUID primary keys and UTC timestamps.

- [ ] **Step 1: Add failing integration tests for sessions, role checks, CSRF, and append-only audit**

```python
def test_sales_cannot_disable_source(client, sales_session, source):
    response = client.post(
        f"/api/v1/sources/{source.id}/disable",
        headers={"X-CSRF-Token": sales_session.csrf},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_logout_revokes_session(client, admin_session):
    assert client.post("/api/v1/auth/logout", headers=admin_session.csrf_headers).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
```

- [ ] **Step 2: Run integration tests against empty PostgreSQL and confirm failure**

Run: `uv run --project backend alembic -c backend/alembic.ini upgrade head && uv run --project backend pytest backend/tests/integration/test_auth.py -v`
Expected: initial migration succeeds; API tests fail before authentication services are added.

- [ ] **Step 3: Implement opaque session cookies and audited role checks**

```python
def create_session_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, sha256(token.encode()).hexdigest()


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role != "admin" and user.role not in roles:
            raise DomainError(403, "FORBIDDEN", "当前角色无权执行此操作")
        return user
    return dependency
```

- [ ] **Step 4: Run migration upgrade/downgrade/upgrade and security tests**

Run: `uv run --project backend pytest backend/tests/integration/test_migrations.py backend/tests/integration/test_auth.py backend/tests/security/test_rbac.py -v`
Expected: PostgreSQL constraints, revoked sessions, role failures, and audit immutability all pass.

- [ ] **Step 5: Commit**

```bash
git add backend && git commit -m "feat: add persistent authentication and audit"
```

### Task 3: Source Admission and Safe CSV/XLSX/DOCX Imports (Stage 2)

**Files:**
- Create: `backend/app/models/imports.py`, `backend/app/api/v1/{sources,imports,jobs}.py`, `backend/app/services/{sources,imports}/service.py`, `backend/app/connectors/{base,demo,file_csv,file_xlsx,file_docx,manual_evidence}.py`, `backend/app/workers/{queues,jobs,scheduler}.py`, `fixtures/demo_companies.{csv,xlsx}`, `fixtures/demo_announcement.docx`
- Test: `backend/tests/unit/test_archive_safety.py`, `backend/tests/integration/test_imports.py`, `backend/tests/security/test_uploads.py`

**Interfaces:**
- Produces: `parse_file(path, media_type) -> Iterable[ParsedRow]`; `create_import_batch()`; `execute_import(batch_id)`; outbox events consumed by a real RQ worker.

- [ ] **Step 1: Write failing parser and duplicate-import tests**

```python
def test_repeated_csv_rows_preserve_raw_evidence_without_duplicate_companies(import_csv, db):
    first = execute_import(import_csv)
    second = execute_import(import_csv)
    assert first.counts["created"] == 3
    assert second.counts["duplicate"] == 4
    assert db.query(Company).count() == 3
    assert all(row.payload_sha256 for row in db.query(RawRecord))
```

- [ ] **Step 2: Confirm parser and idempotency tests fail**

Run: `uv run --project backend pytest backend/tests/integration/test_imports.py backend/tests/security/test_uploads.py -v`
Expected: failure because import connectors and worker jobs are absent.

- [ ] **Step 3: Implement safe parsing and worker-backed imports**

```python
def validate_archive(path: Path, max_uncompressed_bytes: int) -> None:
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        if any(PurePosixPath(m.filename).is_absolute() or ".." in PurePosixPath(m.filename).parts for m in members):
            raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包路径不安全")
        if sum(m.file_size for m in members) > max_uncompressed_bytes:
            raise DomainError(422, "ARCHIVE_UNSAFE", "压缩包解压后超过大小限制")
```

- [ ] **Step 4: Import all three fixtures twice through the real worker**

Run: `uv run --project backend pytest backend/tests/integration/test_imports.py backend/tests/security/test_uploads.py -v`
Expected: raw hashes, table/sheet row locations, duplicate counts, and unsafe archive rejection pass with no online requests.

- [ ] **Step 5: Commit**

```bash
git add backend fixtures && git commit -m "feat: add safe evidence-backed file imports"
```

### Task 4: Company Resolution, ICP, and Lead State (Stage 3)

**Files:**
- Create: `backend/app/models/{companies,leads}.py`, `backend/app/api/v1/{companies,leads}.py`, `backend/app/services/{companies,prospecting}/service.py`, `fixtures/icp_demo.json`
- Test: `backend/tests/unit/{test_normalization,test_scoring,test_states}.py`, `backend/tests/integration/test_company_resolution.py`

**Interfaces:**
- Produces: `normalize_company_name(value)`, `resolve_company(db, row, source, raw_record)`, `score_lead(db, lead_id, rule_id)`, `confirm_lead(db, lead_id, actor_id, version, reason)`; L1/L2 deterministic association and L3 manual candidates.

- [ ] **Step 1: Add failing normalization, score explanation, and fuzzy-merge tests**

```python
def test_fuzzy_name_creates_candidate_without_merging(db, similar_company_rows):
    companies = [resolve_company(db, row, *evidence) for row in similar_company_rows]
    assert companies[0].id != companies[1].id
    assert db.query(DuplicateCandidate).filter_by(status="pending").count() == 1


def test_missing_region_is_explained(icp_rule, lead_without_region):
    result = score_lead(db, lead_without_region.id, icp_rule.id)
    assert "target_region" in result.missing_fields
    assert result.rule_id == icp_rule.id
```

- [ ] **Step 2: Run the focused tests and confirm failure**

Run: `uv run --project backend pytest backend/tests/unit/test_normalization.py backend/tests/integration/test_company_resolution.py -v`
Expected: failure before company and scoring services exist.

- [ ] **Step 3: Implement deterministic resolution and immutable published rules**

```python
def transition_lead(lead: Lead, action: str, reason: str) -> str:
    transitions = {("candidate", "confirm"): "qualified", ("candidate", "disqualify"): "disqualified", ("qualified", "disqualify"): "disqualified"}
    key = (lead.status, action)
    if key not in transitions or (action == "disqualify" and not reason.strip()):
        raise DomainError(409, "INVALID_STATE_TRANSITION", "线索状态转换无效")
    lead.status = transitions[key]
    return lead.status
```

- [ ] **Step 4: Verify exact association, candidate-only fuzzy matching, scoring, and conflicts**

Run: `uv run --project backend pytest backend/tests/unit backend/tests/integration/test_company_resolution.py -v`
Expected: no fuzzy auto-merge; every score has versioned breakdown and missing fields; stale versions return 409.

- [ ] **Step 5: Commit**

```bash
git add backend fixtures && git commit -m "feat: add explainable prospecting and lead qualification"
```

### Task 5: Published Forms and Unified Inbound Identity (Stage 4)

**Files:**
- Create: `backend/app/models/inbound.py`, `backend/app/api/v1/{forms,public}.py`, `backend/app/services/inbound/service.py`, `frontend/src/features/forms/*`, `frontend/src/pages/PublicFormPage.tsx`
- Test: `backend/tests/integration/test_inbound.py`, `backend/tests/security/test_public_forms.py`, `frontend/e2e/inbound.spec.ts`

**Interfaces:**
- Produces: `publish_form()`, `submit_form(slug, payload, notice_version, idempotency_key)`; `ProcessingRecord` with actual purpose and notice hash; normalized encrypted contact points.

- [ ] **Step 1: Add failing notice, deduplication, and eligibility tests**

```python
def test_duplicate_submission_does_not_duplicate_lead(public_client, published_form, submission):
    first = public_client.post(f"/api/public/v1/forms/{published_form.slug}/submissions", json=submission)
    second = public_client.post(f"/api/public/v1/forms/{published_form.slug}/submissions", json=submission)
    assert first.status_code == second.status_code == 202
    assert db.query(Lead).filter_by(origin="inbound").count() == 1


def test_requested_followup_does_not_grant_general_marketing(submission_record):
    assert submission_record.purpose == "requested_followup"
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `uv run --project backend pytest backend/tests/integration/test_inbound.py backend/tests/security/test_public_forms.py -v`
Expected: failure before public form services are added.

- [ ] **Step 3: Implement immutable published notice versions and purpose-limited identity resolution**

```python
eligibility = {
    "requested_followup": "eligible_for_requested_followup",
    "recorded_consent": "eligible_with_recorded_consent",
    "service_message": "eligible_for_service_message",
}
point.outreach_eligibility = eligibility[purpose]
processing = ProcessingRecord(
    subject_type="contact_point", subject_id=point.id,
    purpose=purpose, basis_type=basis_type,
    notice_version=form.notice_version,
    notice_text_hash=sha256(form.notice_text.encode()).hexdigest(),
    evidence_id=evidence.id,
)
```

- [ ] **Step 4: Verify API and real browser submission at desktop and mobile sizes**

Run: `uv run --project backend pytest backend/tests/integration/test_inbound.py backend/tests/security/test_public_forms.py -v`
Run: `npm run test:e2e -- inbound.spec.ts` in `frontend/`
Expected: one contact and lead across retries; public responses reveal no internal IDs; 375px form has no horizontal overflow.

- [ ] **Step 5: Commit**

```bash
git add backend frontend && git commit -m "feat: add compliant inbound forms and identity resolution"
```

### Task 6: AI Drafts, Approval, Outbox, Mailpit, and Suppression (Stages 5—6)

**Files:**
- Create: `backend/app/models/outreach.py`, `backend/app/providers/ai/{base,mock,ollama}.py`, `backend/app/providers/mail/{base,mailpit,smtp}.py`, `backend/app/services/outreach/service.py`, `backend/app/api/v1/{outreach,suppressions,dashboard}.py`, `frontend/src/features/outreach/*`, `frontend/src/pages/UnsubscribePage.tsx`
- Test: `backend/tests/unit/{test_ai_provider,test_outreach_hash}.py`, `backend/tests/integration/{test_outreach,test_unsubscribe}.py`, `frontend/e2e/{demo-flow,compliance-gates}.spec.ts`

**Interfaces:**
- Produces: `AIProvider.generate(AIRequest[T]) -> AIResult[T]`; `create_draft()`, `approve_task()`, `enqueue_task()`, `send_task(task_id)`, `unsubscribe(token)`; approval-bound `content_sha256` and Mailpit Message-ID.

- [ ] **Step 1: Add failing approval invalidation and queued-unsubscribe tests**

```python
def test_edit_after_approval_invalidates_hash(approved_task):
    response = client.patch(f"/api/v1/outreach/tasks/{approved_task.id}", json={"version": 1, "subject": " Revised "})
    assert response.json()["status"] == "draft"
    assert client.post(f"/api/v1/outreach/tasks/{approved_task.id}/enqueue").status_code == 409


def test_unsubscribe_after_enqueue_blocks_worker(queued_task, unsubscribe_token, mailpit):
    assert public_client.post("/api/public/v1/unsubscribe", json={"token": unsubscribe_token}).status_code == 200
    send_task(queued_task.id)
    assert db.get(OutreachTask, queued_task.id).status == "suppressed"
    assert mailpit.count_for_task(queued_task.id) == 0
```

- [ ] **Step 2: Run focused tests and confirm failure**

Run: `uv run --project backend pytest backend/tests/unit/test_ai_provider.py backend/tests/integration/test_outreach.py -v`
Expected: failure before provider and outreach services exist.

- [ ] **Step 3: Implement content-bound approval and final worker gates**

```python
def content_hash(subject: str, body_text: str, contact_point_id: UUID) -> str:
    canonical = json.dumps([subject, body_text, str(contact_point_id)], separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate_send(task: OutreachTask, point: ContactPoint, approval: OutreachApproval) -> None:
    if task.content_sha256 != approval.content_sha256:
        raise DomainError(409, "APPROVAL_HASH_MISMATCH", "审批内容与当前内容不一致")
    if point.outreach_eligibility not in ELIGIBLE_STATES:
        raise DomainError(409, "CONTACT_INELIGIBLE", "联系点不具备当前目的的触达资格")
    if active_suppression_exists(point):
        raise DomainError(409, "SUPPRESSED", "联系点已在抑制名单")
```

- [ ] **Step 4: Run real RQ worker, Mailpit assertions, unsubscribe, and concurrent-worker tests**

Run: `uv run --project backend pytest backend/tests/unit/test_ai_provider.py backend/tests/integration/test_outreach.py backend/tests/integration/test_unsubscribe.py -v`
Expected: deterministic mock output, exactly one Mailpit message, approval invalidation, cancellation, and post-queue suppression all pass.

- [ ] **Step 5: Commit**

```bash
git add backend frontend && git commit -m "feat: add reviewed local outreach and suppression"
```

### Task 7: Complete Frontend and Browser Acceptance (Stage 6)

**Files:**
- Replace: `frontend/src/{App,main}.tsx`, `frontend/src/styles.css`
- Create: `frontend/src/{components,features,layouts,lib,pages}/*`, `frontend/playwright.config.ts`, `frontend/e2e/{responsive,navigation}.spec.ts`
- Test: `frontend/e2e/demo-flow.spec.ts`, `frontend/e2e/compliance-gates.spec.ts`

**Interfaces:**
- Produces: every internal route in architecture §10.1, a typed API client with CSRF/version handling, accessible dialogs/drawer, and real loading/empty/error/forbidden states.

- [ ] **Step 1: Write failing browser checks for every primary navigation item and CTA**

```typescript
for (const item of ["数据源", "导入中心", "企业", "线索池", "ICP 配置", "集客表单", "触达任务", "抑制名单", "审计日志"]) {
  test(`${item} navigation reaches real content`, async ({ page }) => {
    await login(page);
    await page.getByRole("link", { name: item, exact: true }).click();
    await expect(page.getByRole("heading", { name: item, exact: true })).toBeVisible();
  });
}
```

- [ ] **Step 2: Run Playwright and confirm missing-route failures**

Run: `npm run test:e2e -- navigation.spec.ts` in `frontend/`
Expected: failures identify absent routes before implementation.

- [ ] **Step 3: Implement typed route features and accessible responsive components**

```typescript
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRF-Token", readCookie("ai_sales_csrf"));
  const response = await fetch(path, { ...options, headers, credentials: "same-origin" });
  if (!response.ok) throw new ApiError(response.status, await response.json());
  return response.json() as Promise<T>;
}
```

- [ ] **Step 4: Run Chromium E01—E05 and mobile checks**

Run: `npm run test:e2e` in `frontend/`
Expected: full import/form/draft/approval/Mailpit/unsubscribe flow, refresh persistence, concurrency conflict, all navigation, and 375px overflow checks pass.

- [ ] **Step 5: Commit**

```bash
git add frontend && git commit -m "feat: deliver responsive AI sales workspace"
```

### Task 8: Security, Operations, CI, and Final Verification (Stage 7)

**Files:**
- Create: `scripts/{backup.sh,restore.sh,seed_demo.py,demo_flow.py}`, `docs/{api,data-sources,operations}.md`, `docs/verification.md`, `.github/workflows/ci.yml`
- Test: `backend/tests/security/{test_ssrf,test_csv_injection,test_xss,test_object_access}.py`, `backend/tests/integration/test_backup_restore.py`

**Interfaces:**
- Produces: reproducible `make verify`, safe CSV export, fixed-host SSRF validation, evidence/database backup with SHA-256 manifests, Linux CI reports, and truthful verification records.

- [ ] **Step 1: Add failing security and recovery checks**

```python
@pytest.mark.parametrize("url", ["http://127.0.0.1/admin", "http://169.254.169.254/latest", "https://localhost/internal"])
def test_ssrf_rejects_local_targets(url):
    with pytest.raises(DomainError) as error:
        validate_evidence_url(url)
    assert error.value.code == "SSRF_BLOCKED"


def test_csv_formula_is_escaped():
    assert csv_cell("=HYPERLINK(...)") == "'=HYPERLINK(...)"
```

- [ ] **Step 2: Run focused tests and confirm failure**

Run: `uv run --project backend pytest backend/tests/security backend/tests/integration/test_backup_restore.py -v`
Expected: failure before safety utilities and recovery automation are added.

- [ ] **Step 3: Implement explicit allow-list security and verified recovery commands**

```python
def csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text
```

- [ ] **Step 4: Run the complete Linux verification pipeline and restore drill**

Run: `make verify`
Expected: clean PostgreSQL migration, all pytest suites, frontend build, real worker, Mailpit assertions, Chromium E2E, Compose validation, secret scan, and empty-environment restore exit 0.

- [ ] **Step 5: Record actual results and commit**

```bash
git add backend frontend scripts docs .github compose.yaml Makefile README.md
git commit -m "test: verify secure offline sales workflow"
```

## Execution and Evidence

Execution is inline because this session has automatic permissions and no user authorization for delegated subagents. Each task follows the listed test cycle and commit boundary. The plan is complete only when GitHub Actions confirms the same commit has passed real PostgreSQL, Redis/RQ worker, Mailpit, and Playwright checks; any unexecuted optional Ollama, online connector, or real SMTP capability is reported as unverified.
