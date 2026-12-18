# AI Sales 阶段 7 最终验收报告

- Git commit：`a32d5ab935cdd53d18bee622f883b5928f7c5598`（代码、测试与换行修复）
- Alembic revision：`0010_contact_point_raw_links`
- 操作系统／Docker／Python／Node：Windows 11 10.0.26200；Docker Desktop 4.103.0／Engine 29.10.2；WSL2 Linux 6.18.58.1／Debian 13 验收容器；Python 3.12.16；Node.js 20.19.2
- 测试数据：仅合成 fixture 与 `example.invalid` 保留域名
- 默认配置：`demo / mock / Mailpit / online=false / real_sending=false`
- 锁文件内容 SHA-256：`backend/uv.lock`=`d41bfb00278b691e27f0a60e7c32a182c9d815c6f299361baf3fa576ea3c37bc`；`frontend/package-lock.json`=`7982946cd1ba97dfce1dfd40c339058c61f4c1af618fc1ca340aec555bee5f2d`
- 证据路径：本地被 Git 忽略的 `var/stage7/` 与 `var/capacity.json`；不包含真实个人数据或真实证据目录

## 实际命令

所有时间均为 UTC。Linux 容器内直接使用 Compose 服务名连接验收数据库；开发库、测试库、E2E 库、容量库和恢复库互相分离。

| 命令 | 开始与结束时间 | 退出码 | 测试计数／报告 | 备注 |
|---|---|---:|---|---|
| `uv sync --extra dev`＋`npm ci` | 2026-12-18 08:09:05—08:09:47 | 0 | `var/stage7/setup.log` | 干净 checkout 的锁定依赖安装；Python 包使用镜像下载；`make setup` 未单独执行 |
| `make migrate` | 2026-12-18 08:48:17—08:48:21 | 0 | `var/stage7/make-migrate-final.log` | 重复迁移成功；空库升级记录同时见完整 verify；当前为 `0010_contact_point_raw_links (head)` |
| `make test` | 2026-12-18 08:40:42—08:41:54 | 0 | **107 passed、0 skipped**；1 条 Starlette 弃用警告 | `var/stage7/make-test-final.log`；真实 PostgreSQL／Redis／RQ／Mailpit，前端构建成功 |
| `make e2e` | 2026-12-18 08:41:11—08:41:41 | 0 | **10 passed、0 skipped** | `var/stage7/make-e2e.log`；Chromium、真实 worker、Mailpit、375px、角色页面和 XSS 动态用例 |
| `make verify` | 2026-12-18 08:37:05—08:40:03 | 0 | 内部 **107 passed、10 passed、0 skipped**；Ruff 通过；npm audit 0 漏洞 | `var/stage7/make-verify-lf.log`；该工作区内容随后原样提交为 `a32d5ab` |
| `make backup` | 2026-12-18 08:44:58—08:45:02 | 0 | `var/stage7/make-backup-nonempty.log` | 非空合成开发库；清单见 `var/backups/20261218T084458Z/SHA256SUMS` |
| `make restore BACKUP_DIR=var/backups/20261218T084458Z` | 2026-12-18 08:45:16—08:45:22 | 0 | 企业／证据／迁移=`5/7/0010_contact_point_raw_links` | `var/stage7/make-restore-nonempty.log`；目标为新创建的空数据库 `ai_sales_restore_stage7` |

### 失败与环境修复记录

- 08:18:21 与 08:20:08 的两次 `make test` 均在创建测试库前因验收端口转发的 PostgreSQL 认证失败而退出 2；改为容器内直连 Compose `db` 后，08:22:16 的同一命令退出 0，当时为 106 passed。未修改业务代码或测试。
- 08:33:53 的 `make verify` 因 CRLF 导致 `set: pipefail\r: invalid option name`，退出 2。新增 `.gitattributes` 固定 `*.sh` 和 `Makefile` 为 LF，修复包含在 `a32d5ab`。
- Playwright 官方 CDN 下载长时间为 0%，停止残留安装进程后，通过镜像安装相同 Chrome for Testing `160.0.8195.19`／Playwright chromium `v1259`。没有跳过浏览器测试。
- 08:49:12 的提交复验在 107 passed 后，Debian npm 9.2 的 audit quick 端点返回 400，退出 2。升级至 npm 11.11.0 后，08:53:12 的复验再次取得 107 passed，但 audit bulk 端点发生 TLS 连接中断，退出 2。两次日志分别为 `make-verify-a32d5ab.log` 与 `make-verify-a32d5ab-retry.log`；它们不覆盖 08:37 已完成的完整成功运行。
- uv 曾将锁文件镜像地址写入工作区；该工具生成改动已还原。上表锁文件哈希按最终 Git 提交内容计算。

## 关键风险复核

| 验收项 | 实际结果与证据 |
|---|---|
| 重复导入 | `test_upload_preview_mapping_and_idempotent_import`、重复启动幂等及真实 worker 对 CSV／XLSX／DOCX 各导入两次均通过；主体计数与原始记录断言有效 |
| 模糊名称误合并 | `test_fuzzy_name_only_creates_review_candidate` 与标识符冲突用例通过；仅创建待人工处理候选，不自动合并 |
| 审批后编辑 | 草稿／审批／编辑／入队集成流程通过；编辑后回到 `draft`，旧审批不能入队 |
| 入队后退订 | `test_suppression_after_enqueue_blocks_provider` 与真实 Mailpit 退订闭环通过；不调用 Provider，创建抑制记录 |
| 双 worker 并发 | 两个真实 RQ worker 竞争同一发送任务，Mailpit 仅一封邮件；同联系点发送／退订锁顺序测试通过 |
| 崩溃恢复 | 新增 `test_outbox_redispatches_after_commit_crash_without_duplicate_redis_job` 通过：Redis 入队后模拟数据库提交崩溃，Outbox 保持 pending，重投后 Redis 仍只有一个任务；发送结果未知转人工恢复用例通过 |
| 跨组织越权 | 公司 UUID、表单来源、审计过滤、公开 slug 和公开组织 ID 用例通过，越权返回 404／409 且不返回对象内容 |
| SSRF | HTTPS、主机 allowlist、环回、链路本地、用户信息和端口拒绝测试通过；当前无通用在线抓取路径，未执行在线重定向链验收 |
| 恶意上传 | 文件签名不符、ZIP 路径穿越、解压超限和极端压缩比均按预期拒绝；未生成真实恶意文档 |
| XSS | 静态禁止 `dangerouslySetInnerHTML`；新增 Playwright 用例把合成 HTML 载荷经公开表单送入后台，确认按文本显示、无对应 DOM 元素且页面标题未被脚本改写 |
| CSV 注入 | `=、+、-、@、TAB、CR` 前缀均安全转义；正常文本与空值保持预期 |
| 日志脱敏 | 秘密扫描器只报告文件与行号，不输出秘密；联系点／表单脱敏、会话只存哈希及后台安全错误码用例通过。该结论不等于专业秘密扫描或生产日志审计 |

## 业务证据

- 导入批次：`7eb2c27b-b5f1-4cda-9fad-c04b662b7100`；文件 SHA-256=`d1111d4b9c5306ed5321337bdbb677807ebc65e20c6f650f4fb476f9493225e5`；4 行原始记录、3 个企业、1 个相似候选。
- 企业示例：`baaf4be6-adb1-4118-972a-da237545c32f`；关联原始文件证据包括 `b4e436f0-a60d-4676-89be-0de047cb6a42`。
- 线索与评分：lead=`0d18d936-8c29-4f87-ad12-52bc378c9783`；score=`b1697945-553b-4539-9fd1-1aeb0a05782d`；规则=`e38b0f01-f98b-491f-a732-706f5ee264d9`；30 分，缺失字段与证据 ID 已保存。评分由真实 worker 完成。
- 表单提交：`82f0d687-2d36-470a-b7b4-9b62f6ca3e71`；告知版本 `notice-v1`；目的 `requested_followup`。
- AI 运行：`95b24c7e-0910-4827-91a2-eac3b55fd4ae`；`provider=mock`；`generator_label=测试生成器`；`validation_status=valid`。
- 审批任务：`e7dddbc4-d658-4d32-bd1d-07510a691018`；内容 SHA-256=`b761252e2410a595d006b8bf50a24eb45b405c53db7a0b9911549cd67185bfa9`。
- Mailpit Message-ID：`<1b61eaf64329ae122878d4dcac7937b7@ai-sales.local>`；仅本地捕获断言，成功尝试一次。
- 退订与抑制：`suppression.create` 事件对象 `5d137a81-5f4a-43f1-9683-70e6666084a2`，原因 `email_unsubscribe`，活跃抑制生效；`outreach.send`／审批／入队事件关联上述任务 ID。
- 完整安全字段与事件记录保存在 `var/stage7/business-evidence.json`，不包含完整联系人明文。

## 容量与恢复

- 合成规模：50,000 企业、200,000 原始记录、100,000 线索、200,000 互动，计数断言全部通过。
- 硬件：宿主机 12th Gen Intel Core i5-12400，6 核／12 线程，31.72 GiB 内存；Docker 可见 12 CPU、15.48 GiB 内存。
- 查询：企业活跃列表按创建时间倒序取 50 条，暖缓存执行 30 次；p95 **11.318 ms**，低于文档参考预算 500 ms。
- 容量脚本总耗时 **9.042 秒**；Python 3.12.16／Linux x86_64。原始结果为 `var/capacity.json`。
- 该结果只覆盖约定的服务端数据生成和单类列表查询，不代表真实大型文件导入、全链路并发或生产负载能力。
- `make verify` 内的首次恢复源库为 0 企业／0 证据，日志如实保留。随后另行完成非空合成库演练：新空库恢复后为 5 企业／7 证据，迁移版本与源库一致。
- 原文件、恢复文件与数据库证据的 SHA-256 抽样均为 `d1111d4b9c5306ed5321337bdbb677807ebc65e20c6f650f4fb476f9493225e5`。
- 恢复后使用只读审计账户登录：`auth/me`=200、企业列表=200；结构完整的导入写入请求=403，导入批次前后均为 1。证据见 `var/stage7/restore-acceptance.json` 与 `.log`。

## 可选能力

- Ollama：**未运行**；未安装模型、未执行真实模型质量或性能评估。
- GLEIF／SEC／其他在线来源：**未运行**；默认关闭，未连接在线业务服务。
- 真实 SMTP：**未运行**；真实外发保持关闭。
- Firefox／WebKit：**未运行**；本轮按约定使用 Chromium。
- 生产 TLS、真实域名、生产 SMTP 弹跳／投诉、生产监控告警：**未验证**。

## 遗留问题与 Go／No-Go

### 阻碍真实数据离线试点的问题清单

1. 目标真实文件的字段变体、数据质量、来源授权和用途尚未用试点样本复核；需要在不提交真实个人数据的前提下制作代表性合成样本并完成映射验收。
2. 当前 AI 证据仅覆盖 mock；若试点要求真实模型生成内容，Ollama 的事实约束、证据引用、延迟和人工采用率评估是前置阻断项。
3. 容量结果未覆盖目标真实文件的导入吞吐、解析内存和并发负载；需要按试点文件规模补测。
4. 在线重定向抓取链未验收；本轮试点应使用用户主动下载的授权文件。启用任何在线获取前需独立安全验收。
5. 数据来源条款、联系人处理／触达依据和保留策略需要由业务责任人完成真实配置与抽查，合成测试不能替代这一步。

### 最终结论

- **默认离线闭环：Go**。干净安装、空库迁移、107 项后端测试、10 项浏览器测试、真实 worker、本地邮件、退订、安全、约定容量及非空恢复均有实际成功证据；没有关键用例被标记为 skipped。
- **真实业务外发：No-Go**。真实 SMTP、发件域名、真实联系人资格、生产安全与运营验收均未执行，真实外发继续保持关闭。
