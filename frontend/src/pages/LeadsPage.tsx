import { CheckCircle2, ListChecks, Plus, Sparkles, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Loading, Modal, PageHeader, StatusBadge, TableRegion } from "../components/ui";
import { get, idempotency, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Company, Dict, Lead, Rule } from "../lib/types";

const demoDefinition = { pass_score: 60, weights: { target_region: 20, target_industry: 25, verified_qualification: 15, company_size_band: 10, evidence_recency: 10, own_inbound_intent: 20 }, targets: { regions: ["北京市", "上海市"], industries: ["智能制造", "工业软件"] }, rules: { verified_qualification: { require_fact_kind: "human_confirmed" }, own_inbound_intent: { allowed_origins: ["inbound"], ignore_public_web_inference: true } } };

export function LeadsPage() {
  const [status, setStatus] = useState("");
  const { data, error, loading, reload } = useResource(() => Promise.all([get<{ items: Lead[] }>(`/api/v1/leads${status ? `?status=${status}` : ""}`), get<{ items: Rule[] }>("/api/v1/icp-rules"), get<{ items: Company[] }>("/api/v1/companies?page_size=100")]).then(([leads, rules, companies]) => ({ leads: leads.items, rules: rules.items, companies: companies.items })), [status]);
  const [action, setAction] = useState<{ lead: Lead; type: "confirm" | "disqualify" } | null>(null);
  const [binding, setBinding] = useState<Lead | null>(null);
  const [contacts, setContacts] = useState<Dict[]>([]);
  const [contactId, setContactId] = useState("");
  const [reason, setReason] = useState("人工核验符合目标市场");
  const [message, setMessage] = useState("");
  const run = async (fn: () => Promise<unknown>) => { try { await fn(); setAction(null); reload(); } catch (reasonValue) { setMessage(reasonValue instanceof Error ? reasonValue.message : "操作失败"); } };
  const score = (lead: Lead) => run(async () => { const rule = data!.rules.find((item) => item.status === "published"); if (!rule) throw new Error("请先发布 ICP 规则"); await post(`/api/v1/leads/${lead.id}/score`, { rule_id: rule.id, version: lead.version }, idempotency()); window.setTimeout(reload, 1600); });
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载线索"} onRetry={reload} />;
  const companyName = (id: string) => data.companies.find((company) => company.id === id)?.legal_name || id;
  const openBinding = async (lead: Lead) => {
    const company = await get<Company>(`/api/v1/companies/${lead.company_id}`);
    setContacts(company.contacts || []);
    setContactId(company.contacts?.[0]?.id || "");
    setBinding(lead);
  };
  return <><PageHeader eyebrow="Prospecting" title="线索池" description="分数只是规则解释，不等于触达授权。候选必须人工确认，公开联系人仍需独立资格复核。" actions={<select aria-label="按状态筛选" className="field w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">全部状态</option><option value="candidate">候选</option><option value="qualified">已合格</option><option value="nurturing">培育中</option><option value="disqualified">不合格</option></select>} />
    {message && <div role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}
    <Card className="overflow-hidden">{data.leads.length ? <TableRegion label="线索列表"><table className="data-table"><thead><tr><th>企业</th><th>来源</th><th>评分</th><th>状态</th><th>操作</th></tr></thead><tbody>{data.leads.map((lead) => <tr key={lead.id}><td data-label="企业"><div className="font-semibold">{companyName(lead.company_id)}</div><div className="mt-1 break-all font-mono text-[11px] text-black/35">{lead.id}</div></td><td data-label="来源"><Badge tone={lead.origin === "inbound" ? "green" : "neutral"}>{lead.origin}</Badge></td><td data-label="评分">{lead.score ? <><div className="font-bold">{lead.score.total_score} 分</div><div className="mt-1 text-xs text-black/45">缺失 {lead.score.missing_fields.join("、") || "无"}</div></> : <span className="text-sm text-black/40">未评分</span>}</td><td data-label="状态"><StatusBadge status={lead.status} /></td><td data-label="操作"><div className="flex flex-wrap gap-2">{["qualified", "nurturing"].includes(lead.status) && !lead.primary_contact_id && <Button size="small" variant="amber" onClick={() => openBinding(lead)}>绑定联系人</Button>}<Button size="small" variant="secondary" onClick={() => score(lead)}><Sparkles className="h-3 w-3" />评分</Button>{lead.status === "candidate" && <Button size="small" onClick={() => { setAction({ lead, type: "confirm" }); setReason("人工核验符合目标市场"); }}><CheckCircle2 className="h-3 w-3" />确认</Button>}{["candidate", "qualified"].includes(lead.status) && <Button size="small" variant="danger" onClick={() => { setAction({ lead, type: "disqualify" }); setReason("人工判定不再符合目标"); }}><XCircle className="h-3 w-3" />驳回</Button>}</div></td></tr>)}</tbody></table></TableRegion> : <EmptyState title="暂无匹配线索" description="从企业详情创建候选，或发布公开表单获取主动留资。" />}</Card>
    <Modal open={!!action} onClose={() => setAction(null)} title={action?.type === "confirm" ? "确认线索合格" : "驳回线索"} description={action ? companyName(action.lead.company_id) : ""}><div className="space-y-4"><Field label="操作原因" htmlFor="lead-action-reason"><textarea id="lead-action-reason" className="field" value={reason} onChange={(e) => setReason(e.target.value)} /></Field><div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setAction(null)}>取消</Button><Button variant={action?.type === "disqualify" ? "danger" : "primary"} onClick={() => action && run(() => post(`/api/v1/leads/${action.lead.id}/${action.type}`, { version: action.lead.version, reason }))}>提交状态变更</Button></div></div></Modal>
    <Modal open={!!binding} onClose={() => setBinding(null)} title="绑定线索联系人" description="只显示同一企业下的联系人；公开联系人仍需独立资格复核。"><div className="space-y-4"><Field label="联系人" htmlFor="bind-contact"><select id="bind-contact" className="field" value={contactId} onChange={(e) => setContactId(e.target.value)}><option value="">选择联系人</option>{contacts.map((contact) => <option key={contact.id} value={contact.id}>{contact.full_name} · {contact.points?.[0]?.masked_value || "无联系点"}</option>)}</select></Field><Button className="w-full" disabled={!contactId} onClick={() => binding && run(() => post(`/api/v1/leads/${binding.id}/bind-contact`, { contact_id: contactId, version: binding.version }))}>确认绑定</Button></div></Modal>
  </>;
}

export function RulesPage() {
  const { data, error, loading, reload } = useResource(() => get<{ items: Rule[] }>("/api/v1/icp-rules"), []);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("新 ICP 规则");
  const [definition, setDefinition] = useState(JSON.stringify(demoDefinition, null, 2));
  const [message, setMessage] = useState("");
  const create = async (event: FormEvent) => { event.preventDefault(); try { await post("/api/v1/icp-rules", { name, definition: JSON.parse(definition) }); setOpen(false); reload(); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "创建失败"); } };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载规则"} onRetry={reload} />;
  return <><PageHeader eyebrow="Explainable ICP" title="ICP 规则" description="发布后版本不可变。缺失字段单独列出，不作为负向事实，也不自动授权触达。" actions={<Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />创建规则版本</Button>} />
    {message && <div role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}<div className="grid gap-4 lg:grid-cols-2">{data.items.map((rule) => <Card key={rule.id} className="p-5"><div className="flex items-start justify-between"><div><h2 className="font-bold">{rule.name}</h2><p className="mt-1 text-sm text-black/45">版本 {rule.version} · 合格线 {rule.definition.pass_score}</p></div><StatusBadge status={rule.status} /></div><div className="mt-4 grid grid-cols-2 gap-2 text-sm">{Object.entries(rule.definition.weights || {}).map(([key, value]) => <div key={key} className="rounded-lg bg-black/3 p-2"><span className="text-black/50">{key}</span><span className="float-right font-bold">{String(value)}</span></div>)}</div>{rule.status === "draft" && <Button className="mt-4" onClick={async () => { await post(`/api/v1/icp-rules/${rule.id}/publish`); reload(); }}><ListChecks className="h-4 w-4" />发布不可变版本</Button>}</Card>)}</div>
    <Modal open={open} onClose={() => setOpen(false)} title="创建 ICP 草稿" description="可以调整合成权重和目标值；发布前服务端再次校验。" wide><form className="space-y-4" onSubmit={create}><Field label="规则名称" htmlFor="rule-name"><input id="rule-name" className="field" value={name} onChange={(e) => setName(e.target.value)} /></Field><Field label="定义 JSON" htmlFor="rule-definition"><textarea id="rule-definition" className="field min-h-96 font-mono text-xs" value={definition} onChange={(e) => setDefinition(e.target.value)} /></Field><div className="flex justify-end"><Button type="submit">保存草稿</Button></div></form></Modal>
  </>;
}
