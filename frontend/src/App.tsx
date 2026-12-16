import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, post } from "./api";
import type { Conversation, ConversationDetail, KnowledgeItem, Lead, Metrics } from "./types";

type View = "inbox" | "leads" | "review" | "knowledge" | "dashboard";

const views: Array<{ id: View; label: string; short: string }> = [
  { id: "inbox", label: "会话工作台", short: "会话" },
  { id: "leads", label: "线索管理", short: "线索" },
  { id: "review", label: "评论审核", short: "审核" },
  { id: "knowledge", label: "知识库", short: "知识" },
  { id: "dashboard", label: "数据看板", short: "看板" },
];

const statusLabels: Record<string, string> = {
  NEW: "新会话", AI_ACTIVE: "AI 接待中", HUMAN_ACTIVE: "人工接待中", REVIEW_REQUIRED: "待审核",
  LEAD_CAPTURED: "已留资", CRM_SYNCED: "已同步 CRM", CLOSED: "已关闭", CLOSED_OPT_OUT: "已退订",
  NEEDS_HUMAN: "待人工跟进", REJECTED: "已驳回", IGNORED: "已忽略", PUBLISHED: "已发布",
  DRAFT: "草稿", ARCHIVED: "已归档", SENT: "已发送", QUEUED: "待发送", CANCELLED: "已取消",
  RECEIVED: "已接收", UNSUPPORTED: "待人工识别", FAILED: "发送失败", RETRY: "等待重试",
};

function StatusPill({ status }: { status: string }) {
  return <span className={`status status-${status.toLowerCase()}`}>{statusLabels[status] || status}</span>;
}

function formatTime(value: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function App() {
  const [view, setView] = useState<View>("inbox");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [review, setReview] = useState<Lead[]>([]);
  const [knowledge, setKnowledge] = useState<KnowledgeItem[]>([]);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [reply, setReply] = useState("");
  const [toast, setToast] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showKnowledgeForm, setShowKnowledgeForm] = useState(false);
  const [knowledgeForm, setKnowledgeForm] = useState({ note_ref: "", title: "", question: "", answer: "" });

  const notify = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(""), 3200);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [conversationData, leadData, reviewData, knowledgeData, metricData] = await Promise.all([
        api<{ items: Conversation[] }>("/api/v1/conversations"),
        api<{ items: Lead[] }>("/api/v1/leads"),
        api<{ items: Lead[] }>("/api/v1/review-queue"),
        api<{ items: KnowledgeItem[] }>("/api/v1/knowledge-items"),
        api<Metrics>("/api/v1/metrics/overview"),
      ]);
      setConversations(conversationData.items);
      setLeads(leadData.items);
      setReview(reviewData.items);
      setKnowledge(knowledgeData.items);
      setMetrics(metricData);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法连接后端服务");
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    const data = await api<ConversationDetail>(`/api/v1/conversations/${id}`);
    setDetail(data);
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 5000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    if (!selectedId && conversations.length) setSelectedId(conversations[0].id);
    if (selectedId && !conversations.some((item) => item.id === selectedId)) setSelectedId(null);
  }, [conversations, selectedId]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId).catch((reason) => setError(String(reason)));
    else setDetail(null);
  }, [selectedId, loadDetail, conversations]);

  async function run(operation: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    try {
      await operation();
      notify(success);
      await refresh();
      if (selectedId) await loadDetail(selectedId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "操作失败");
    } finally {
      setBusy(false);
    }
  }

  const latestAi = detail?.ai_runs.at(-1);
  const canReply = detail?.human_active && !["CLOSED", "CLOSED_OPT_OUT"].includes(detail.status);

  async function submitReply(event: FormEvent) {
    event.preventDefault();
    if (!detail || !reply.trim()) return;
    const text = reply.trim();
    await run(async () => {
      await post(`/api/v1/conversations/${detail.id}/messages`, { version: detail.version, text });
      await post("/api/v1/outbox/process");
      setReply("");
    }, "回复已进入 Outbox，并完成本地发送处理");
  }

  function openConversation(id: string) {
    setSelectedId(id);
    setView("inbox");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">Q</span><div><strong>询光</strong><small>AI 接待中台</small></div></div>
        <div className="environment"><span className="live-dot" />LOCAL · MOCK</div>
        <nav>
          <p className="nav-caption">工作空间</p>
          {views.map((item) => (
            <button key={item.id} className={view === item.id ? "nav-item active" : "nav-item"} onClick={() => setView(item.id)}>
              <span className="nav-symbol">{item.short.slice(0, 1)}</span>{item.label}
              {item.id === "review" && review.length > 0 && <span className="nav-count">{review.length}</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-note">
          <strong>安全发送已启用</strong>
          <p>所有外发消息均经过授权、接管、频控与内容策略校验。</p>
        </div>
        <div className="account-card"><span className="avatar">主</span><div><strong>本地主管</strong><small>supervisor · 演示角色</small></div></div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div><p className="eyebrow">授权客户运营</p><h1>{views.find((item) => item.id === view)?.label}</h1></div>
          <div className="top-actions">
            <span className={metrics?.ai_auto_send_enabled ? "mode-badge enabled" : "mode-badge"}>
              AI {metrics?.ai_auto_send_enabled ? "白名单自动回复" : "仅建议模式"}
            </span>
            <button className="button secondary" disabled={busy} onClick={() => void run(() => post("/api/v1/outbox/process"), "发送队列处理完成")}>处理发送队列</button>
            <button className="icon-button" title="刷新数据" onClick={() => void refresh()}>刷新</button>
          </div>
        </header>

        {error && <div className="alert"><span>{error}</span><button onClick={() => setError("")}>关闭</button></div>}

        {view === "inbox" && (
          <section className="inbox-layout">
            <div className="conversation-list panel">
              <div className="panel-heading"><div><strong>咨询会话</strong><span>{conversations.length} 个会话</span></div><span className="subtle">最近更新</span></div>
              <div className="conversation-scroll">
                {conversations.map((item) => (
                  <button key={item.id} className={selectedId === item.id ? "conversation-item selected" : "conversation-item"} onClick={() => setSelectedId(item.id)}>
                    <span className="avatar user-avatar">{(item.contact_name || "客").slice(0, 1)}</span>
                    <span className="conversation-copy">
                      <span className="conversation-name"><strong>{item.contact_name || "测试用户"}</strong><time>{formatTime(item.updated_at)}</time></span>
                      <span className="contact-ref">{item.contact_ref}</span>
                      <span className="conversation-meta"><StatusPill status={item.status} /><span>{item.source_content_ref || "无来源笔记"}</span></span>
                    </span>
                  </button>
                ))}
                {!conversations.length && <div className="empty-state"><span className="empty-mark">0</span><strong>还没有咨询会话</strong><p>启动后端后，运行 Mock 演示脚本注入一条真实 HTTP 回调。</p><code>python scripts/demo_flow.py --inject-only</code></div>}
              </div>
            </div>

            <div className="chat-panel panel">
              {detail ? <>
                <div className="chat-header">
                  <div><strong>{detail.contact_name || detail.contact_ref}</strong><span>{detail.contact_permission} · {detail.id.slice(0, 8)}</span></div>
                  <div className="chat-actions">
                    {detail.human_active ? <button className="button secondary" disabled={busy} onClick={() => void run(() => post(`/api/v1/conversations/${detail.id}/release`, { version: detail.version, reason: "主管确认恢复 AI" }), "已释放人工接管")}>释放接管</button> : <button className="button primary" disabled={busy || detail.status === "CLOSED_OPT_OUT"} onClick={() => void run(() => post(`/api/v1/conversations/${detail.id}/takeover`, { version: detail.version, reason: "坐席主动接管" }), "已接管，待发送 AI 任务已失效")}>人工接管</button>}
                    <button className="button ghost" disabled={busy} onClick={() => { if (window.confirm("确认关闭当前会话？待发送任务将取消。")) void run(() => post(`/api/v1/conversations/${detail.id}/close`, { version: detail.version, reason: "坐席结束会话" }), "会话已关闭"); }}>关闭</button>
                  </div>
                </div>
                <div className="message-scroll">
                  <div className="timeline-label">会话与发送记录全程可审计</div>
                  {detail.messages.map((message) => (
                    <div key={message.id} className={message.direction === "OUTBOUND" ? "message-row outbound" : "message-row"}>
                      {message.direction === "INBOUND" && <span className="avatar user-avatar">客</span>}
                      <div className="message-block">
                        <div className="message-bubble">{message.content.text || `[${message.type} 消息]`}</div>
                        <div className="message-info">{formatTime(message.created_at)}{message.direction === "OUTBOUND" && <StatusPill status={message.delivery_status} />}</div>
                      </div>
                    </div>
                  ))}
                  {latestAi && <div className="ai-suggestion">
                    <div className="ai-title"><span className="ai-mark">AI</span><strong>接待建议</strong><span>置信度 {Math.round(latestAi.output.confidence * 100)}%</span></div>
                    <p>{latestAi.output.reply_text}</p>
                    <div className="ai-evidence"><span>{latestAi.model}</span><span>{latestAi.prompt_version}</span><span>{latestAi.knowledge_refs.length} 条知识依据</span></div>
                    {latestAi.output.handoff_reason && <div className="handoff-reason">转人工原因：{latestAi.output.handoff_reason}</div>}
                    {canReply && <button className="text-button" onClick={() => setReply(latestAi.output.reply_text)}>采用此建议</button>}
                  </div>}
                </div>
                <form className="reply-box" onSubmit={submitReply}>
                  <textarea value={reply} onChange={(event) => setReply(event.target.value)} placeholder={canReply ? "输入人工回复。发送前仍会经过完整策略检查…" : "请先人工接管；退订或已关闭会话不可回复"} disabled={!canReply || busy} />
                  <div className="reply-footer"><span>消息将进入 Outbox，入队不代表已送达</span><button className="button primary" disabled={!canReply || busy || !reply.trim()}>发送回复</button></div>
                </form>
              </> : <div className="empty-state centered"><strong>选择一个会话开始接待</strong><p>可查看消息、AI 依据、发送决策与线索摘要。</p></div>}
            </div>

            <aside className="lead-panel panel">
              {detail?.lead ? <>
                <div className="panel-heading"><div><strong>线索摘要</strong><span>实时同步</span></div><StatusPill status={detail.lead.status} /></div>
                <div className="score-card"><div><span>意向评分</span><strong>{detail.lead.score}<small>/100</small></strong></div><div className="score-track"><span style={{ width: `${detail.lead.score}%` }} /></div></div>
                <dl className="detail-list">
                  <div><dt>意向产品</dt><dd>{detail.lead.product_id || "待确认"}</dd></div>
                  <div><dt>来源类型</dt><dd>{detail.lead.source_type}</dd></div>
                  <div><dt>来源笔记</dt><dd>{detail.lead.source_content_ref || "—"}</dd></div>
                  <div><dt>负责人</dt><dd>{detail.lead.owner_agent_id || "未分配"}</dd></div>
                  <div><dt>CRM 外部 ID</dt><dd>{detail.lead.crm_external_id || "未同步"}</dd></div>
                </dl>
                <div className="lead-section"><h3>结构化需求</h3>{Object.entries(detail.lead.extracted_fields).length ? Object.entries(detail.lead.extracted_fields).map(([key, value]) => <div className="field-row" key={key}><span>{key}</span><strong>{String(value)}</strong></div>) : <p className="muted-copy">暂未提取到需求字段</p>}</div>
                <div className="lead-section"><h3>评分依据</h3>{detail.lead.score_reasons.map((reason) => <div className="reason-row" key={reason.rule}><span>{reason.reason}</span><strong>+{reason.points}</strong></div>)}</div>
                <div className="lead-section"><h3>下一步</h3><p className="next-action">{detail.lead.next_action || "继续了解用户需求"}</p></div>
                <button className="danger-button" disabled={busy || detail.contact_permission === "OPT_OUT"} onClick={() => { if (window.confirm("确认标记拒绝联系？所有待发送任务将取消。")) void run(() => post(`/api/v1/leads/${detail.lead!.id}/opt-out`, { reason: "工作台人工标记" }), "已退订并取消待发送任务"); }}>标记拒绝联系</button>
              </> : <div className="empty-state centered"><strong>暂无线索</strong></div>}
            </aside>
          </section>
        )}

        {view === "leads" && <section className="panel content-panel">
          <div className="section-header"><div><h2>线索全生命周期</h2><p>咨询、留资、负责人和 CRM 状态统一追踪</p></div><span className="large-number">{leads.length}</span></div>
          <div className="table-wrap"><table><thead><tr><th>线索 / 产品</th><th>来源</th><th>意向</th><th>状态</th><th>负责人</th><th>CRM</th><th>操作</th></tr></thead><tbody>
            {leads.map((lead) => <tr key={lead.id}><td><strong>{lead.product_id || "待确认"}</strong><small>{lead.id.slice(0, 12)}</small></td><td>{lead.source_type}<small>{lead.source_content_ref}</small></td><td><span className="table-score">{lead.score}</span></td><td><StatusPill status={lead.status} /></td><td>{lead.owner_agent_id || "未分配"}</td><td>{lead.crm_external_id || "—"}</td><td className="table-actions"><button onClick={() => lead.conversation_id && openConversation(lead.conversation_id)}>查看</button>{!lead.owner_agent_id && <button onClick={() => void run(() => api(`/api/v1/leads/${lead.id}`, { method: "PATCH", body: JSON.stringify({ version: lead.version, owner_agent_id: "local-supervisor" }) }), "已分配负责人")}>认领</button>}{lead.status !== "CLOSED_OPT_OUT" && <button className="danger-text" onClick={() => void run(() => post(`/api/v1/leads/${lead.id}/opt-out`, { reason: "线索管理人工退订" }), "已退订")}>退订</button>}</td></tr>)}
          </tbody></table></div>
        </section>}

        {view === "review" && <section className="panel content-panel">
          <div className="section-header"><div><h2>评论意向人工审核</h2><p>审核通过不等于获得私信授权，只允许公开回复或等待用户主动咨询</p></div><span className="large-number">{review.length}</span></div>
          {!review.length && <div className="empty-state"><strong>审核队列已清空</strong><p>新的授权范围内评论会出现在这里。</p></div>}
          <div className="review-grid">{review.map((lead) => <article className="review-card" key={lead.id}><div className="review-card-top"><StatusPill status={lead.status} /><span className="table-score">{lead.score} 分</span></div><h3>{lead.product_id || "潜在业务需求"}</h3><p>{lead.next_action}</p><dl><div><dt>来源</dt><dd>{lead.source_content_ref}</dd></div><div><dt>授权状态</dt><dd>COMMENT_ONLY</dd></div></dl><div className="review-actions"><button className="button primary" onClick={() => void run(() => post(`/api/v1/review-queue/${lead.id}/decision`, { decision: "APPROVE", reason: "仅人工公开回复" }), "已审核，未授予私信权限")}>审核保留</button><button className="button secondary" onClick={() => void run(() => post(`/api/v1/review-queue/${lead.id}/decision`, { decision: "IGNORE", reason: "无需跟进" }), "已忽略")}>忽略</button></div></article>)}</div>
        </section>}

        {view === "knowledge" && <section className="panel content-panel">
          <div className="section-header"><div><h2>一笔记一卡片</h2><p>AI 只能引用已发布且在有效期内的知识版本</p></div><button className="button primary" onClick={() => setShowKnowledgeForm(!showKnowledgeForm)}>新建知识版本</button></div>
          {showKnowledgeForm && <form className="knowledge-form" onSubmit={(event) => { event.preventDefault(); void run(() => post("/api/v1/knowledge-items", { note_ref: knowledgeForm.note_ref, title: knowledgeForm.title, product_id: "yashanghui_entrepreneur_program", target_audience: "待业务确认", facts: [knowledgeForm.answer], faq: [{ question: knowledgeForm.question, answer: knowledgeForm.answer, keywords: [knowledgeForm.question] }], forbidden_claims: ["保证结果"], lead_goal: "human_follow_up" }), "草稿已创建，请审核发布").then(() => setShowKnowledgeForm(false)); }}>
            <label>笔记引用<input required value={knowledgeForm.note_ref} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, note_ref: event.target.value })} placeholder="例如 note_021" /></label>
            <label>内部标题<input required value={knowledgeForm.title} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, title: event.target.value })} /></label>
            <label>高频问题<input required value={knowledgeForm.question} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, question: event.target.value })} /></label>
            <label className="wide">标准答案<textarea required value={knowledgeForm.answer} onChange={(event) => setKnowledgeForm({ ...knowledgeForm, answer: event.target.value })} /></label>
            <button className="button primary">保存草稿</button>
          </form>}
          <div className="knowledge-grid">{knowledge.map((item) => <article className="knowledge-card" key={item.id}><div className="knowledge-top"><span className="note-ref">{item.note_ref}</span><StatusPill status={item.status} /></div><h3>{item.title}</h3><p>{item.target_audience}</p><div className="knowledge-stats"><span><strong>{item.facts.length}</strong> 条事实</span><span><strong>{item.faq.length}</strong> 组 FAQ</span><span>v{item.version}</span></div><div className="forbidden">禁用承诺：{item.forbidden_claims.join("、")}</div>{item.status === "DRAFT" && <button className="button secondary full" onClick={() => void run(() => post(`/api/v1/knowledge-items/${item.id}/publish`), "知识版本已发布")}>审核并发布</button>}</article>)}</div>
        </section>}

        {view === "dashboard" && <section className="dashboard">
          <div className="metric-grid">{[
            ["授权咨询会话", metrics?.conversations, "统一承接入站咨询"],
            ["有效留资", metrics?.lead_captured, "官方组件留资事件"],
            ["人工接管", metrics?.human_handoffs, "高风险与高意向转人工"],
            ["AI 运行", metrics?.ai_runs, "建议与依据可回溯"],
          ].map(([label, value, help]) => <article className="metric-card" key={String(label)}><span>{label}</span><strong>{value ?? "—"}</strong><small>{help}</small></article>)}</div>
          <div className="dashboard-grid"><article className="panel chart-card"><div className="section-header"><div><h2>接待转化概览</h2><p>关注有效线索与服务质量，而非陌生群发量</p></div></div><div className="funnel-row"><span>咨询会话</span><div><i style={{ width: "100%" }} /></div><strong>{metrics?.conversations || 0}</strong></div><div className="funnel-row"><span>有效留资</span><div><i style={{ width: `${metrics?.conversations ? Math.max(5, (metrics.lead_captured / metrics.conversations) * 100) : 0}%` }} /></div><strong>{metrics?.lead_captured || 0}</strong></div><div className="funnel-row"><span>人工接管</span><div><i className="amber" style={{ width: `${metrics?.conversations ? Math.max(5, (metrics.human_handoffs / metrics.conversations) * 100) : 0}%` }} /></div><strong>{metrics?.human_handoffs || 0}</strong></div></article>
          <article className="panel safety-card"><div className="section-header"><div><h2>发送安全</h2><p>硬性风控实时生效</p></div></div><div className="safety-row"><span>待发送 / 重试</span><strong>{metrics?.outbox_pending || 0}</strong></div><div className="safety-row"><span>永久失败 / 死信</span><strong>{metrics?.outbox_failed || 0}</strong></div><div className="safety-row"><span>策略阻断</span><strong>{metrics?.policy_denied || 0}</strong></div><div className="safety-checks"><p>授权校验<span>已启用</span></p><p>退订硬阻断<span>已启用</span></p><p>发送前二次校验<span>已启用</span></p></div></article></div>
        </section>}
      </main>
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

export default App;
