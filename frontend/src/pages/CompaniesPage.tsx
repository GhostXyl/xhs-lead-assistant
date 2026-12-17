import { GitMerge, Plus, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useOutletContext, useParams } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Loading, Modal, PageHeader, StatusBadge, TableRegion } from "../components/ui";
import { get, idempotency, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Company, Dict, Source, User } from "../lib/types";

export function CompaniesPage() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const { role } = useOutletContext<User>();
  const canCreate = ["admin", "operator"].includes(role);
  const { data, error, loading, reload } = useResource(() => Promise.all([get<{ items: Company[] }>(`/api/v1/companies?search=${encodeURIComponent(query)}`), canCreate ? get<{ items: Source[] }>("/api/v1/sources") : Promise.resolve({ items: [] })]).then(([companies, sources]) => ({ companies: companies.items, sources: sources.items })), [query, canCreate]);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [values, setValues] = useState({ legal_name: "", region: "", industry: "", qualification: "", website: "" });
  const create = async (event: FormEvent) => {
    event.preventDefault();
    try { await post("/api/v1/companies", { ...values, source_id: data!.sources.find((source) => source.enabled)?.id, country_code: "CN" }); setOpen(false); setValues({ legal_name: "", region: "", industry: "", qualification: "", website: "" }); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "创建失败"); }
  };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载企业"} onRetry={reload} />;
  return <><PageHeader eyebrow="Customer pool" title="统一企业池" description="标准字段与原始事实分层保存。相似名称只产生候选，不会自动合并。" actions={canCreate ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />手工创建</Button> : undefined} />
    <form className="mb-5 flex max-w-xl gap-2" onSubmit={(event) => { event.preventDefault(); setQuery(search); }}><label htmlFor="company-search" className="sr-only">搜索企业</label><input id="company-search" className="field" placeholder="搜索标准化企业名称" value={search} onChange={(e) => setSearch(e.target.value)} /><Button variant="secondary" type="submit"><Search className="h-4 w-4" />搜索</Button></form>
    {message && <div role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}
    <Card className="overflow-hidden">{data.companies.length ? <TableRegion label="企业列表"><table className="data-table"><thead><tr><th>企业</th><th>国家／地区</th><th>网站</th><th>版本</th><th>操作</th></tr></thead><tbody>{data.companies.map((company) => <tr key={company.id}><td data-label="企业"><Link className="font-semibold text-pine hover:underline" to={`/companies/${company.id}`}>{company.legal_name}</Link><div className="mt-1 text-xs text-black/40">{company.normalized_name}</div></td><td data-label="国家／地区">{company.country_code} · {company.region || "地区缺失"}</td><td data-label="网站"><span className="break-all text-sm">{company.website || "—"}</span></td><td data-label="版本">v{company.version}</td><td data-label="操作"><Link className="inline-flex min-h-11 items-center text-sm font-semibold text-pine" to={`/companies/${company.id}`}>查看证据</Link></td></tr>)}</tbody></table></TableRegion> : <EmptyState title="没有匹配的企业" description="调整搜索，或从导入中心上传企业文件。" />}</Card>
    <Modal open={open} onClose={() => setOpen(false)} title="手工创建企业" description="使用已启用的内部来源保存人工录入证据。"><form className="grid gap-4 sm:grid-cols-2" onSubmit={create}>{([["legal_name", "法定名称"], ["region", "地区"], ["industry", "行业"], ["qualification", "资质"], ["website", "网站"]] as const).map(([key, label]) => <Field key={key} label={label} htmlFor={`company-${key}`}><input id={`company-${key}`} className="field" value={values[key]} onChange={(e) => setValues({ ...values, [key]: e.target.value })} required={key === "legal_name"} /></Field>)}<div className="flex justify-end gap-2 sm:col-span-2"><Button variant="secondary" onClick={() => setOpen(false)}>取消</Button><Button type="submit">创建企业</Button></div></form></Modal>
  </>;
}

export function CompanyDetailPage() {
  const { role } = useOutletContext<User>();
  const canMerge = ["admin", "operator"].includes(role);
  const canCreateLead = ["admin", "operator", "sales"].includes(role);
  const { id = "" } = useParams();
  const { data, error, loading, reload } = useResource(() => Promise.all([get<Company>(`/api/v1/companies/${id}`), get<{ items: Dict[] }>(`/api/v1/companies/${id}/evidence`), get<{ items: Dict[] }>(`/api/v1/companies/${id}/duplicates`).catch(() => ({ items: [] }))]).then(([company, evidence, duplicates]) => ({ company, evidence: evidence.items, duplicates: duplicates.items })), [id]);
  const [message, setMessage] = useState("");
  const [mergeOpen, setMergeOpen] = useState(false);
  const [merge, setMerge] = useState({ target_company_id: "", reason: "" });
  const action = async (fn: () => Promise<unknown>) => { try { await fn(); setMessage("操作已记录并写入审计"); reload(); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "操作失败"); } };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载企业详情"} onRetry={reload} />;
  const { company } = data;
  return <><PageHeader eyebrow={`${company.country_code} · ${company.region || "地区待补充"}`} title={company.legal_name} description={`标准化名称：${company.normalized_name} · 对象版本 v${company.version}`} actions={<>{canMerge && <Button variant="secondary" onClick={() => setMergeOpen(true)}><GitMerge className="h-4 w-4" />人工合并</Button>}{canCreateLead && <Button onClick={() => action(() => post(`/api/v1/companies/${company.id}/leads`, { origin: "prospecting" }, idempotency()))}><Plus className="h-4 w-4" />创建候选线索</Button>}</>} />
    {message && <div role="status" className="mb-4 rounded-xl bg-mint p-3 text-sm text-pine">{message}</div>}
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(300px,.7fr)]"><div className="space-y-5"><Card className="p-5 sm:p-6"><h2 className="mb-4 text-lg font-bold">字段级事实</h2>{company.facts?.length ? <div className="space-y-3">{company.facts.map((fact) => <div key={fact.id} className="rounded-xl border border-black/6 p-4"><div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{fact.field_name}</span><Badge tone={fact.fact_kind === "human_confirmed" ? "green" : "neutral"}>{fact.fact_kind}</Badge></div><div className="preserve mt-2 text-sm text-black/65">{typeof fact.value_json === "string" ? fact.value_json : JSON.stringify(fact.value_json)}</div><div className="mt-3 flex items-center justify-between gap-3"><span className="text-xs text-black/40">证据 {fact.evidence_id || "—"}</span>{fact.fact_kind === "source_observed" && <Button size="small" variant="secondary" onClick={() => action(() => post(`/api/v1/companies/${company.id}/facts/${fact.id}/confirm`, { version: company.version, value_json: fact.value_json }))}>人工确认</Button>}</div></div>)}</div> : <EmptyState title="暂无事实" description="导入或人工创建后会保留来源观察。" />}</Card>
      <Card className="p-5 sm:p-6"><h2 className="mb-4 text-lg font-bold">关联线索</h2>{company.leads?.length ? <div className="space-y-2">{company.leads.map((lead) => <Link to="/leads" key={lead.id} className="flex items-center justify-between rounded-xl border border-black/5 px-4 py-3"><span className="text-sm">{lead.origin}</span><StatusBadge status={lead.status} /></Link>)}</div> : <EmptyState title="暂无线索" description="创建候选后仍需人工确认合格。" />}</Card></div>
      <div className="space-y-5"><Card className="p-5"><h2 className="mb-4 font-bold">证据时间线</h2>{data.evidence.length ? <div className="space-y-4">{data.evidence.map((item) => <div key={item.id} className="border-l-2 border-pine/25 pl-4"><div className="text-sm font-semibold">{item.media_type}</div><p className="preserve mt-1 text-xs leading-5 text-black/50">{item.excerpt}</p><div className="mt-2 break-all font-mono text-[11px] text-black/35">{item.sha256}</div><div className="mt-1 text-xs text-black/40">{item.metadata_safe?.location ? JSON.stringify(item.metadata_safe.location) : "人工证据"}</div></div>)}</div> : <EmptyState title="暂无证据" description="外部事实必须能回到来源。" />}</Card>
      <Card className="p-5"><h2 className="mb-4 font-bold">候选重复</h2>{data.duplicates.length ? <div className="space-y-2">{data.duplicates.map((item) => <div key={item.id} className="rounded-xl bg-amber-50 p-3 text-sm"><div className="font-semibold">{item.candidate_name}</div><div className="mt-1 text-xs text-black/45">相似度 {Number(item.score).toFixed(2)} · 必须人工处理</div></div>)}</div> : <p className="text-sm text-black/45">没有待处理候选。</p>}</Card></div></div>
    <Modal open={mergeOpen} onClose={() => setMergeOpen(false)} title={`合并「${company.legal_name}」`} description="原始记录保留，关联事实和线索移动到目标企业。此操作需要明确理由。"><div className="space-y-4"><Field label="目标企业 UUID" htmlFor="merge-target"><input id="merge-target" className="field font-mono text-xs" value={merge.target_company_id} onChange={(e) => setMerge({ ...merge, target_company_id: e.target.value })} /></Field><Field label="合并理由" htmlFor="merge-reason"><textarea id="merge-reason" className="field" value={merge.reason} onChange={(e) => setMerge({ ...merge, reason: e.target.value })} /></Field><div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setMergeOpen(false)}>保留独立</Button><Button variant="danger" onClick={() => action(async () => { await post(`/api/v1/companies/${company.id}/merge`, { ...merge, version: company.version, field_selection: { region: "source" } }); setMergeOpen(false); })}>确认合并</Button></div></div></Modal>
  </>;
}
