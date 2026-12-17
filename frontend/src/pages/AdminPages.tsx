import { Activity, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Loading, Modal, PageHeader, StatusBadge, TableRegion } from "../components/ui";
import { get, patch as patchRights, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Dict } from "../lib/types";

export function SuppressionsPage() {
  const { data, error, loading, reload } = useResource(() => get<{ items: Dict[] }>("/api/v1/suppressions"), []);
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState({ value: "", reason: "explicit_opt_out" });
  const [message, setMessage] = useState("");
  const create = async (event: FormEvent) => { event.preventDefault(); try { await post("/api/v1/suppressions", { channel: "email", ...values }); setOpen(false); setValues({ value: "", reason: "explicit_opt_out" }); reload(); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "新增失败"); } };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载抑制名单"} onRetry={reload} />;
  return <><PageHeader eyebrow="Mandatory gate" title="抑制名单" description="活跃抑制优先于所有营销任务。新增抑制会取消关联的未发送任务，worker 仍会再次检查。" actions={<Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />人工新增</Button>} />{message && <div role="alert" className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}<Card className="overflow-hidden">{data.items.length ? <TableRegion label="抑制名单"><table className="data-table"><thead><tr><th>联系点</th><th>渠道</th><th>原因</th><th>状态</th><th>创建时间</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td data-label="联系点" className="font-semibold">{item.masked_value}</td><td data-label="渠道">{item.channel}</td><td data-label="原因">{item.reason}</td><td data-label="状态"><Badge tone={item.active ? "red" : "neutral"}>{item.active ? "活跃抑制" : "已停用"}</Badge></td><td data-label="创建时间">{new Date(item.created_at).toLocaleString("zh-CN")}</td></tr>)}</tbody></table></TableRegion> : <EmptyState title="暂无抑制记录" description="邮件退订或人工拉黑会进入这里。" />}</Card><Modal open={open} onClose={() => setOpen(false)} title="新增抑制" description="这会阻止后续触达并取消未发送任务，请确认对象地址。"><form className="space-y-4" onSubmit={create}><Field label="邮箱" htmlFor="suppression-value"><input id="suppression-value" className="field" type="email" value={values.value} onChange={(e) => setValues({ ...values, value: e.target.value })} required /></Field><Field label="原因" htmlFor="suppression-reason"><input id="suppression-reason" className="field" value={values.reason} onChange={(e) => setValues({ ...values, reason: e.target.value })} /></Field><Button type="submit" variant="danger" className="w-full">确认新增抑制</Button></form></Modal></>;
}

export function SettingsPage() {
  const { data, error, loading, reload } = useResource(() => get<Dict>("/api/v1/settings/providers"), []);
  const [message, setMessage] = useState("");
  const test = async (provider: string) => { try { const result = await post<Dict>("/api/v1/settings/test", { provider }); setMessage(result.message); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "测试失败"); } };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载设置"} onRetry={reload} />;
  const items = [["数据模式", data.data_mode], ["AI Provider", `${data.ai_provider} · ${data.ai_label}`], ["邮件 Provider", `${data.mail_provider} · ${data.mail_label}`], ["在线连接器", data.online_connectors_enabled ? "开启" : "关闭"], ["真实外发", data.real_sending_enabled ? "开启" : "关闭"], ["每日发送上限", `${data.daily_limit} 封`], ["收件人冷却期", `${data.recipient_cooldown_days} 天`]];
  return <><PageHeader eyebrow="Safe configuration" title="提供者与安全设置" description="页面只显示安全配置状态，不返回密码、密钥或完整环境变量。" /><div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]"><Card className="p-5 sm:p-6"><h2 className="mb-5 text-lg font-bold">当前运行姿态</h2><div className="divide-y divide-black/6">{items.map(([label, value]) => <div key={label} className="flex items-center justify-between gap-4 py-4 text-sm"><span className="text-black/50">{label}</span><strong className="text-right">{value}</strong></div>)}</div></Card><Card className="p-5"><h2 className="font-bold">连接测试</h2><p className="mt-2 text-sm leading-6 text-black/45">测试不携带真实个人数据，也不会下载模型或发送邮件。</p><div className="mt-5 space-y-2"><Button variant="secondary" className="w-full" onClick={() => test("mock")}><ShieldCheck className="h-4 w-4" />测试生成器</Button><Button variant="secondary" className="w-full" onClick={() => test("mailpit")}><Activity className="h-4 w-4" />Mailpit SMTP</Button><Button variant="secondary" className="w-full" onClick={() => test("ollama")}><RefreshCw className="h-4 w-4" />可选 Ollama</Button></div>{message && <div role="status" className="mt-4 rounded-xl bg-mint p-3 text-sm text-pine">{message}</div>}</Card></div></>;
}

export function AuditPage() {
  const [action, setAction] = useState("");
  const { data, error, loading, reload } = useResource(() => get<{ items: Dict[] }>(`/api/v1/audit-logs${action ? `?action=${encodeURIComponent(action)}` : ""}`), [action]);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载审计日志"} onRetry={reload} />;
  return <><PageHeader eyebrow="Append-only" title="审计日志" description="只追加记录操作者、对象、请求 ID 和前后状态哈希，不提供修改或删除接口。" actions={<input aria-label="按动作筛选" className="field w-auto" placeholder="例如 outreach.approve" value={action} onChange={(e) => setAction(e.target.value)} />} /><Card className="overflow-hidden">{data.items.length ? <TableRegion label="审计日志"><table className="data-table"><thead><tr><th>动作</th><th>对象</th><th>操作者</th><th>请求 ID</th><th>时间</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td data-label="动作"><Badge>{item.action}</Badge></td><td data-label="对象"><div className="text-sm">{item.object_type}</div><div className="mt-1 break-all font-mono text-[11px] text-black/35">{item.object_id}</div></td><td data-label="操作者"><span className="break-all font-mono text-xs">{item.actor_id || "公开／系统"}</span></td><td data-label="请求 ID"><span className="break-all font-mono text-xs">{item.request_id}</span></td><td data-label="时间">{new Date(item.created_at).toLocaleString("zh-CN")}</td></tr>)}</tbody></table></TableRegion> : <EmptyState title="暂无匹配日志" description="登录、导入、审批和发送等动作会留下记录。" />}</Card></>;
}


export function RightsPage() {
  const { data, error, loading, reload } = useResource(() => get<{ items: Dict[] }>("/api/v1/rights-requests"), []);
  const [verifyItem, setVerifyItem] = useState<Dict | null>(null);
  const [verificationEvidence, setVerificationEvidence] = useState("");
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载权利请求"} onRetry={reload} />;
  const next: Dict = { received: "verifying", verifying: "processing", processing: "completed" };
  const update = async (item: Dict) => {
    if (item.status === "verifying") { setVerificationEvidence(""); setVerifyItem(item); return; }
    await patchRights(`/api/v1/rights-requests/${item.id}`, { version: item.version, status: next[item.status], resolution: `人工${next[item.status]}处理记录`, verification_evidence: item.status === "processing" ? verificationEvidence : undefined });
    reload();
  };
  return <><PageHeader eyebrow="Privacy operations" title="权利请求" description="公开入口只收集最小必要信息；查阅、更正、删除和撤回必须完成身份核验后处理。" /><Card className="overflow-hidden">{data.items.length ? <TableRegion label="权利请求列表"><table className="data-table"><thead><tr><th>联系方式</th><th>类型</th><th>状态</th><th>到期时间</th><th>处理</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td data-label="联系方式">{item.masked_contact}</td><td data-label="类型"><Badge>{item.request_type}</Badge></td><td data-label="状态"><StatusBadge status={item.status} /></td><td data-label="到期时间">{new Date(item.due_at).toLocaleDateString("zh-CN")}</td><td data-label="处理">{next[item.status] ? <Button size="small" variant="secondary" onClick={() => update(item)}>推进到 {next[item.status]}</Button> : <span className="text-sm text-black/45">流程已结束{item.report_path && <a className="ml-2 font-semibold text-pine" href={`/api/v1/rights-requests/${item.id}/report`}>下载报告</a>}</span>}</td></tr>)}</tbody></table></TableRegion> : <EmptyState title="暂无权利请求" description="公开入口收到请求后会显示脱敏记录和到期时间。" />}</Card><Modal open={!!verifyItem} onClose={() => setVerifyItem(null)} title="记录身份核验依据" description="进入处理前必须填写实际核验内容；此记录与核验人和时间关联。"><div className="space-y-4"><Field label="核验依据" htmlFor="rights-verification-evidence"><textarea id="rights-verification-evidence" className="field" value={verificationEvidence} onChange={(e) => setVerificationEvidence(e.target.value)} /></Field><Button className="w-full" disabled={!verificationEvidence.trim()} onClick={async () => { if (verifyItem) { await patchRights(`/api/v1/rights-requests/${verifyItem.id}`, { version: verifyItem.version, status: "processing", resolution: "身份核验完成，进入处理", verification_evidence: verificationEvidence }); setVerifyItem(null); reload(); } }}>确认核验并进入处理</Button></div></Modal></>;
}
