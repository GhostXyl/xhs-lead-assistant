# AI Sales 验收记录

## 范围与环境

- 测试数据：仅仓库内合成 fixture 与 `example.invalid` 保留域名。
- 默认配置：`demo / mock / Mailpit / online=false / real_sending=false`。
- 最终运行环境：GitHub Actions Ubuntu、Python 3.12、Node.js 22、PostgreSQL 16、Redis 7、Mailpit、Chromium。
- 本机 Windows 只用于隔离单元测试与前端构建，不作为真实 RQ worker 验收环境。

## 已执行的阶段记录

| 阶段 | 提交／CI | 实际结果 |
|---|---|---|
| 阶段 0 | `0e098e5` | 6 项配置／健康／秘密检查通过；前端构建通过；npm audit 0 漏洞 |
| 阶段 1 | `90ce296`，[CI 49745887334](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49745887334) | 真实 PostgreSQL 迁移、认证、RBAC、审计、构建和依赖检查成功 |
| 阶段 2 | `2c5f47e`，[CI 49749717993](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49749717993) | 真实 RQ worker 导入 CSV／XLSX／DOCX 各两次成功；修复 worker 模块导入问题 |
| 阶段 3 | `17209c0`，[CI 49755249805](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49755249805) | 企业查重、ICP、线索状态、真实 worker 和 7 家企业去重断言成功 |
| 阶段 4 | `6827482`，[CI 49757100482](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49757100482) | 公开表单、告知、归并、限流、加密联系点和 PostgreSQL 迁移成功 |
| 阶段 5 | `fb9824b`，[CI 49760495615](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49760495615) | 草稿审批、发送前闸门、双 worker 一封 Mailpit 邮件、退订和抑制成功 |
| 阶段 6 | `f3cd4a8`，[CI 49766404184](https://github.com/GhostXyl/xhs-lead-assistant/actions/runs/49766404184) | 全管理工作台、公开表单、权利请求、375px、完整导入到退订 E2E 成功 |

## 阶段 7 的失败与修复记录

- `32e0672`：完整验证第一次运行，`make test` 的管理数据库认证失败。诊断为 `str(SQLAlchemy URL)` 将合成密码替换为 `***`。
- `91c50c5`：增加标准错误捕获，取得完整 traceback；没有把缺失日志当作业务错误。
- `0ceb70a`：改用 `render_as_string(hide_password=False)` 后，`make test` 实际执行并通过 **79 项 PostgreSQL 后端测试**，前端构建、Ruff、npm audit 也通过。
- 同一运行暴露重复 E2E 使用开发数据库造成多个 `deletion` 标签和旧线索状态冲突。
- `e946e16`：每轮 E2E 改为独立新建的 `ai_sales_e2e_test`、Redis 14 和空 Mailpit；保留原断言，不通过删除测试掩盖问题。

## 当前待完成项

- 最新环境隔离提交需要完成推送和完整 CI。
- `make verify` 中的容量、备份与恢复步骤需要整条命令成功后才可声明通过。
- 最终 `main` 合并与远程提交一致性尚未执行。

## 可选能力

- Ollama：适配器已实现，真实模型质量未验证；未自动下载模型。
- GLEIF／SEC／其他在线来源：默认关闭，未执行在线验收。
- 真实 SMTP：默认关闭，未执行真实外发。
- 多租户 SaaS、高可用和生产真实业务发送不属于本次默认验收。
