# API 契约

内部 API 使用 `/api/v1`，公开接口使用 `/api/public/v1`。所有字段使用 `snake_case`。列表默认限制页大小，`page_size` 最大 100。

## 认证、错误与并发

- 登录后服务端只保存会话令牌哈希。会话 Cookie 为 `HttpOnly`、`SameSite=Lax`，生产要求 `Secure`。
- 内部修改请求需要 `X-CSRF-Token`，其值来自 `ai_sales_csrf` Cookie。
- 创建导入、线索、草稿、评分和入队使用 `Idempotency-Key`。
- 修改使用对象 `version`；冲突返回 `409 VERSION_CONFLICT`。
- 统一错误包含 `error.code`、`error.message`、`error.request_id` 和可选 `details`，不返回堆栈、SQL 或秘密。

```json
{
  "error": {
    "code": "CONTACT_INELIGIBLE",
    "message": "联系点不具备当前目的的触达资格",
    "request_id": "req_..."
  }
}
```

## 主要内部路由

| 资源 | 路由与动作 |
|---|---|
| 认证 | `POST /auth/login`、`POST /auth/logout`、`GET /auth/me`、`POST /auth/users` |
| 来源 | `GET/POST /sources`、`GET/PATCH /sources/{id}`、`enable`、`disable` |
| 导入 | `GET/POST /imports`、`preview`、`mapping`、`start`；`GET /jobs/{id}` |
| 企业 | `GET/POST /companies`、`GET /companies/{id}`、`evidence`、`duplicates`、`merge`、`leads`、`facts/{id}/confirm` |
| 线索 | `GET /leads`、`GET /leads/{id}`、`confirm`、`disqualify`、`start-nurturing`、`score` |
| ICP | `GET/POST /icp-rules`、`POST /icp-rules/{id}/publish` |
| 集客 | `GET/POST /forms`、`PATCH /forms/{id}`、`publish`、`submissions` |
| 触达 | `POST /outreach/drafts`、`GET /outreach/tasks`、`GET/PATCH /outreach/tasks/{id}`、`submit-review`、`approve`、`reject`、`enqueue`、`cancel` |
| 抑制 | `GET/POST /suppressions` |
| 权利请求 | `GET /rights-requests`、`PATCH /rights-requests/{id}` |
| 导出 | `POST /exports/companies`、`GET /exports/{job_id}/download` |
| 其他 | `GET /dashboard/summary`、`GET /audit-logs`、`GET /settings/providers`、`POST /settings/test`、`GET /ai-runs/{id}` |

草稿和评分是异步任务；响应中的 `job_id` 用于读取安全进度。AI 运行记录包含 provider、模板、Schema 版本、证据 ID 和测试生成器标识。

## 公开接口

- `GET /api/public/v1/forms/{slug}`：只返回已发布字段、告知与成功提示。
- `POST /api/public/v1/forms/{slug}/submissions`：限流、蜜罐、请求体限制、告知版本校验和去重。
- `GET /api/public/v1/unsubscribe`、`POST /api/public/v1/unsubscribe`：高熵限定用途令牌，重复提交幂等。
- `POST /api/public/v1/rights-requests`：最小化收集，后续身份核验，不返回内部 ID。

## 发送状态

`sent` 在 Mailpit 模式只表示“已投递到本地捕获服务”。worker 在 Provider 前重新检查环境、审批哈希、线索、联系点目的、抑制、每日限额和冷却期。退订或驳回会取消相关未发送任务。
