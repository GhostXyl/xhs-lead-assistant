# AI Sales

离线优先的统一客户池、AI 拓客、AI 集客与人工审批触达系统。实施蓝图见 `docs/architecture.md`，当前按 `docs/superpowers/plans/2026-12-16-ai-sales-mvp.md` 分阶段交付。

## 安全默认值

- 数据：合成 fixture 与用户主动导入的文件
- AI：明确标识的确定性测试生成器
- 邮件：仅投递到本机 Mailpit
- 在线连接器：关闭
- 真实外发：关闭
- 触达：人工审批，发送前再次检查资格、抑制和频控

## 环境要求

- Python 3.12、Node.js 20+、uv
- Docker Compose，或可提供 PostgreSQL 16、Redis 7 和 Mailpit 的 Linux 环境
- Windows 的真实 RQ worker 通过 Docker、WSL2 或 Linux CI 运行

首次安装依赖和拉取镜像需要网络；默认业务闭环不访问外部企业数据、模型或真实邮件服务。

## 统一命令

```bash
make setup
make infra
make migrate
make seed-demo
make dev
make demo
make test
make e2e
make verify
```

`make backup` 与 `make restore` 用于数据库和证据备份恢复。所有命令都在 Linux CI 中验证；本机缺少 Docker 时只能独立运行后端单元测试和前端构建，不能据此宣称真实 worker 或 Mailpit 已验收。

## 当前实施状态

阶段 0 建立配置、Compose、依赖锁和统一入口。业务模型、API、worker 与管理页面由后续阶段实现；README 将在每项能力实际验证后更新。

## 仓库边界

`.env`、`var/`、真实客户文件、导出和本地模型缓存均被 Git 忽略。`scripts/check_no_secrets.py` 提供基础秘密检查，不替代专业扫描工具。旧小红书 MVP 保留在 Git 历史提交 `3b0d7a8` 中。
