# AGENTS.md

## 工作方式
- 开始任何阶段前阅读 `docs/architecture.md` 的相关章节和当前代码。
- 功能实施按 `docs/superpowers/plans/2026-12-16-ai-sales-mvp.md`；审查修复按 `docs/superpowers/plans/2026-12-17-code-review-fixes.md`。一次只完成当前任务，不顺手扩大范围。
- 每阶段实际运行约定测试；失败必须定位、修复并重跑。
- 报告修改文件、真实命令、退出码、测试结果和未验证事项。
- 不修改与本项目无关的文件，不覆盖用户未授权的更改。
- 阶段 0—7 为默认范围；Ollama、在线连接器和真实 SMTP 只有用户明确要求时才启用。

## 默认环境
- `APP_ENV=development`，`DATA_MODE=demo`，`AI_PROVIDER=mock`。
- `MAIL_PROVIDER=mailpit`，`ENABLE_REAL_SENDING=false`。
- `ONLINE_CONNECTORS_ENABLED=false`，不访问真实企业数据服务。
- Windows 下真实 worker 只通过 WSL2、Docker 或 Linux CI 验收；同步调用仅用于隔离单元测试。

## 禁止事项
- 不读取、打印或提交真实 `.env`、API Key、Token、SecretKey、SMTP 密码。
- 不绕过验证码、登录、反爬、访问控制或数据源技术限制。
- 不把公开联系人直接标记为可营销，不让 AI 自动批准或发送。
- 不用硬编码列表、静态截图、永久同步队列或跳过测试冒充完成。
- 不为了通过测试而删除权限、状态机、退订、抑制、SSRF 或上传检查。
- 不把 SQLite 测试结果作为 PostgreSQL 专有约束、索引或最终集成验收证据。

## 完成定义
- Alembic 可在空 PostgreSQL 数据库升级，downgrade 路径经过测试。
- 后端单元／集成／安全测试和前端构建通过。
- 真实 RQ worker 至少完成一次导入、草稿和 Mailpit 投递。
- Playwright 完整闭环、退订闭环、主要导航和 375px 检查通过。
- 页面无死按钮，所有外部事实可追溯，mock 在界面明确标注。
- 备份与空环境恢复演练有真实结果记录。
- README 只陈述已实际验证的能力和命令。
