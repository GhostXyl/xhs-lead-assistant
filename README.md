# AI Sales

统一客户池＋AI 拓客＋AI 集客＋人工审批触达。系统以 FastAPI 模块化单体、PostgreSQL、Redis/RQ、React/TypeScript、Mailpit 实现离线优先的业务闭环。

## 已实现

- **来源与证据**：来源准入、CSV／XLSX／DOCX 安全导入、原始记录、文件哈希、工作表／表格／行号定位。
- **统一客户池**：企业、标识符、别名、字段级事实、候选查重、可审计人工合并。
- **AI 拓客**：不可变 ICP 版本、确定性评分、缺失字段解释、候选线索人工确认。
- **AI 集客**：发布表单、告知版本、目的选择、提交去重、加密联系点和统一归并。
- **AI 触达**：确定性测试生成器、可选 Ollama 适配器、内容哈希审批、Outbox、真实 RQ worker、Mailpit 投递。
- **安全与运营**：会话、RBAC、CSRF、登录／公开接口限流、审计、抑制、退订、权利请求、异步脱敏 CSV 导出、备份恢复和容量检查。

## 安全默认姿态

| 项目 | 默认值 |
|---|---|
| 数据 | `demo`／用户主动上传的文件 |
| AI | `mock`，界面明确显示“测试生成器” |
| 邮件 | Mailpit 本地捕获 |
| 在线连接器 | 关闭 |
| 真实外发 | 关闭 |
| 公开联系人 | `blocked_pending_review` |
| 触达 | 全部需要人工审批 |

真实外发、真实模型质量、GLEIF／SEC 在线连接器和生产级高可用不属于默认验收结果。

## 环境要求

- Python 3.12、Node.js 20+、uv、Make
- Docker Compose，提供 PostgreSQL 16、Redis 7、Mailpit
- Linux、macOS 或 Windows WSL2；RQ worker 不使用原生 Windows 验收

首次安装依赖和拉取镜像需要网络。安装完成后的默认业务流不访问外部企业数据、云模型或真实邮件服务。

## 从零启动

```bash
make setup       # 安装锁定依赖，生成仅本机使用的 .env，不打印随机密钥
make infra       # 启动并等待 PostgreSQL、Redis、Mailpit
make migrate     # Alembic 升级到最新迁移
make seed-demo   # 幂等创建演示组织、五类用户、ICP 和公开表单
make dev         # 启动 API、worker、dispatcher 和前端
```

另开终端：

```bash
make demo        # 执行真实浏览器演示闭环
make test        # 使用独立测试数据库运行后端测试并构建前端
make e2e         # 对已启动的本地应用运行全部 Playwright 用例
```

本地入口：

- 管理工作台：http://localhost:5173
- API 文档：http://localhost:8000/docs
- 公开表单：http://localhost:5173/f/product-inquiry
- Mailpit：http://localhost:8025

合成演示账户使用保留域名 `example.invalid`：

| 角色 | 邮箱 | 密码 |
|---|---|---|
| 管理员 | `admin@example.invalid` | `DemoPass123!` |
| 销售运营 | `operator@example.invalid` | `DemoPass123!` |
| 销售 | `sales@example.invalid` | `DemoPass123!` |
| 审批人 | `approver@example.invalid` | `DemoPass123!` |
| 只读审计员 | `auditor@example.invalid` | `DemoPass123!` |

## 验证与运维

```bash
make verify      # 迁移、测试、构建、真实 worker、E2E、容量、备份和恢复
make capacity    # 独立容量库：5 万企业／20 万原始记录／10 万线索／20 万互动
make backup
RESTORE_CONFIRM=RESTORE_AI_SALES_DEMO RESTORE_DATABASE=ai_sales_restore_test make restore BACKUP_DIR="var/backups/<时间>"
```

`make restore` 通过 `BACKUP_DIR` 传递备份目录，实际恢复约束见 `docs/operations.md`。`make reset-demo` 还需要显式 `RESET_CONFIRM=DELETE_DEMO_DATA`。

详细契约与文档：

- `docs/architecture.md`：完整架构、范围与验收契约
- `docs/api.md`：API 与安全边界
- `docs/data-sources.md`：来源登记和导入操作
- `docs/operations.md`：运行、备份、恢复、容量和排障
- `docs/verification.md`：最终实际命令、结果与未验证项
- `docs/acceptance-stage7.md`：阶段 7 干净 checkout 的附录 C 最终验收报告
- `docs/superpowers/plans/2026-12-16-ai-sales-mvp.md`：分阶段实施记录

`.env`、真实客户文件、证据、导出、数据库卷和测试产物不会进入 Git。`scripts/check_no_secrets.py` 提供基础秘密检查。
