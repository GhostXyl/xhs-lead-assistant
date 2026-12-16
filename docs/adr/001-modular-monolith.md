# ADR-001：模块化单体

- 状态：已接受
- 背景：首版服务单一组织，核心风险是证据、状态与发送控制的一致性。
- 决策：使用 FastAPI 模块化单体与 PostgreSQL 事务，按 sources、imports、companies、prospecting、inbound、outreach 划分应用服务。
- 后果：共享统一客户池和审计，不引入分布式事务。只有出现独立扩容或团队边界时才评估拆分。
