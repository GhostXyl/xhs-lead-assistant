# 小红书客户触达与 AI 接待系统 · 本地 MVP

根据架构计划实现的可运行工程。当前仅使用 **Mock Provider、Mock AI 和 Mock CRM**，用于验证自有系统业务闭环；不操作小红书客户端，也不包含爬虫、群控或未经证实的官方接口。

## 已实现

- Webhook：HMAC-SHA256 验签、时间戳防重放、原始事件持久化、事件/消息去重、未知类型审计。
- 会话：统一私信/评论/留资事件、来源归因、状态机、人工接管/释放/关闭、乐观锁与审计。
- 发送安全：沟通授权、退订名单、人工接管、发送窗口、联系人/账号频控、内容检查、知识版本、账号/全局 AI 开关、发送时段。
- Outbox：业务消息与任务关联、幂等键、执行前二次校验、临时错误指数退避、永久失败、死信、回执回写。
- AI：Mock 结构化输出、来源笔记优先检索、已发布知识校验、价格实时工具 Mock、低置信/投诉/人工请求转接管。
- 线索：结构化需求、可解释评分、授权评论意向识别、广告/无关内容过滤、投诉风险转人工、评论人工审核、官方留资事件模型、Mock CRM 幂等同步、手机号脱敏。
- Console：会话、AI 建议、人工回复、接管、退订、线索认领、评论审核、知识草稿/发布、指标看板。
- 20 张亚商汇课程知识卡片，依据机构提供的《上海交大教育集团·亚商汇》PPT 初始化；当期师资、排期、参访和费用仍需在正式发布前复核。

## 运行要求

- Python 3.11+（文档推荐 3.12，本实现兼容 3.11）
- Node.js 20+
- 本地默认 SQLite，无需 Docker、PostgreSQL 或 Redis

## 启动

在项目根目录执行：

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e 'backend[dev]'
cd frontend && npm install && cd ..
```

分别打开三个终端。

终端 1：API 与 Webhook（工作目录 `backend`）：

```bash
../.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

终端 2：Outbox / CRM Worker（工作目录 `backend`）：

```bash
../.venv/Scripts/python -m app.worker
```

终端 3：React 工作台（工作目录 `frontend`）：

```bash
npm run dev
```

打开 `http://127.0.0.1:5173`，API 文档位于 `http://127.0.0.1:8000/docs`。

## 端到端演示

API 启动后，在项目根目录运行（脚本仅使用 Python 标准库）：

```bash
python scripts/demo_flow.py
```

脚本通过真实 HTTP 请求完成：签名回调 → 重复回调去重 → AI 建议 → 人工接管 → 人工回复 → Outbox 发送回执，同时注入评论审核与留资事件。

仅注入工作台演示数据：

```bash
python scripts/demo_flow.py --inject-only
```

本地数据库默认为 `backend/xhs_mvp.db`。删除该文件可重置演示数据。

## 测试与构建

```bash
cd backend && ../.venv/Scripts/python -m pytest
cd ../frontend && npm run build
```

## 显式开启本地 AI 自动回复

默认 `AI_AUTO_SEND_ENABLED=false`，AI 只生成建议。仅在本地 Mock 环境测试自动回复时，启动 API 和 Worker 前设置：

```bash
export AI_AUTO_SEND_ENABLED=true
export AI_ALLOWED_ACCOUNT_IDS='*'
export AI_ALLOWED_HOURS='00:00-23:59'
```

生产环境不能使用通配符，应填写明确账号 ID，并经过变更审批。`AI_ALLOWED_HOURS` 使用 Asia/Shanghai 时区。

## 配置与真实接入

配置样例见 `deploy/env.example`。本机环境变量优先于默认值；示例文件不会被自动加载。需要 PostgreSQL 时可安装 `backend[postgres]` 并设置 `DATABASE_URL=postgresql+psycopg://...`。

真实服务商接入必须在 `app/channels/` 新增 Adapter，并根据正式文档实现验签、字段转换、发送、错误分类和契约测试。已根据官方公开文档实现授权 URL 构造与刷新 Token 客户端（`channels/xiaohongshu_oauth.py`），官方核查记录见 `docs/xiaohongshu-integration.md`。完整消息接口仍需企业登录后的正式文档。当前 Mock HMAC 格式、发送窗口、频次和价格均为本地演示规则，**不是小红书官方规则或报价**。

## 尚未达到生产上线的部分

- 本地角色请求头只是演示 RBAC，不是生产身份认证；生产需接入 SSO/OIDC、完整权限矩阵与密钥管理。
- 当前用 `create_all` 管理本地表结构；生产应补 Alembic 迁移、PostgreSQL/pgvector、Redis 分布式锁和独立任务队列。
- Mock AI 不是真实大模型；生产需 Model Gateway、超时/限流、JSON Schema 验证和至少 200 条业务评测集。
- 评论公开回复、真实官方留资组件和真实 CRM HTTP Connector 留待取得正式接口文档后实现。
- 数据删除/导出、对象加密存储、完整 SLA、OpenTelemetry 与生产容器部署仍需在对应阶段完成。
