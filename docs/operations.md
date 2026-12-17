# 运维与故障排查

## 进程与端口

`make dev` 管理 API、真实 RQ worker、Outbox dispatcher 和 Vite 前端。日志写入 `var/log/`，退出时清理子进程。

| 服务 | 默认地址 |
|---|---|
| 前端 | `127.0.0.1:5173` |
| API | `127.0.0.1:8000` |
| PostgreSQL | `127.0.0.1:5432` |
| Redis | `127.0.0.1:6379` |
| Mailpit SMTP／UI | `127.0.0.1:1025`／`8025` |

`/health/live` 只表示进程存活；`/health/ready` 检查必要数据库和 Redis。可选 Ollama 或在线来源故障不影响默认就绪状态。

## 测试与完整验收

- `make test`：自动创建／复用 `ai_sales_test`，运行后端测试和前端构建。
- `make e2e`：对已启动的本地应用执行 Chromium、真实 worker、Mailpit 和移动视口用例。
- `make verify`：配置与秘密检查、迁移、测试、Ruff、npm audit、完整 E2E、容量、备份和恢复。
- CI 上传失败时的 Playwright trace／截图，以及成功时的 `var/capacity.json` 报告。

SQLite 只用于本机隔离红绿开发；PostgreSQL 约束、迁移、并发和最终集成结果由 Linux CI 验证。

## 备份

```bash
make backup
```

每次备份写入 `var/backups/<UTC 时间>/`，包含自定义格式数据库 dump、证据归档、配置模板、迁移版本和 SHA-256 清单。`var/backups/latest` 记录最近备份目录。Redis 不是事实备份来源，秘密不进入备份。

## 恢复演练

```bash
RESTORE_CONFIRM=RESTORE_AI_SALES_DEMO \
RESTORE_DATABASE=ai_sales_restore_test \
bash scripts/restore.sh var/backups/<时间>
```

恢复仅允许开发环境和 `ai_sales_restore_*` 目标。脚本校验备份哈希与归档路径，在独立数据库恢复，并比较企业数、证据数和 Alembic 版本。证据恢复到 `var/restore_test/`。生产恢复需要另行设计访问控制、停机和回退流程。

## 容量检查

```bash
make capacity
```

脚本重建专用的 `ai_sales_capacity_test`，迁移后使用服务端合成数据生成 5 万企业、20 万原始记录、10 万线索和 20 万互动。报告包含计数、暖缓存列表查询 p95、总耗时、操作系统、CPU 和 Python 版本。该结果只代表记录环境，不构成其他硬件上的性能承诺。

## 安全重置

```bash
RESET_CONFIRM=DELETE_DEMO_DATA make reset-demo
```

只允许开发／测试数据库，清空演示组织级联数据后重新迁移检查和装载种子。不要把该命令用于真实客户数据库。

## 常见问题

| 现象 | 检查与处理 |
|---|---|
| worker 不处理任务 | 检查 Redis 逻辑库、`QUEUE_PREFIX`、Outbox pending 和 `var/log/`；Windows 使用 WSL2／Docker |
| 数据库连接失败 | 检查 Compose 健康、数据库名、端口和迁移版本 |
| 邮件未出现 | 检查任务状态、`send_attempts`、Mailpit 端口和本地 API，不改真实 SMTP |
| 审批后不能入队 | 比较内容哈希；任何主题、正文、联系点或目的变化都需要重新审批 |
| 退订后任务被阻断 | 这是预期行为；检查抑制记录和任务取消审计 |
| 公开表单 429 | 等待限流窗口或使用独立测试环境，不删除生产限流 |
| 文件被拒绝 | 检查真实格式、ZIP 安全、大小、行数和字段映射，不关闭安全预检 |
| AI 显示测试生成器 | 默认预期；Ollama 需要独立安装、配置与合成契约测试 |
