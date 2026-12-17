import { Database, Plus, RefreshCw } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Loading, Modal, PageHeader, TableRegion } from "../components/ui";
import { get, patch, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Source } from "../lib/types";

const initial = { name: "", publisher: "", mode: "file", source_type: "official_list", terms_url: "", commercial_use: "unknown", personal_data: "possible", retention_days: 30, automation_allowed: false };

export function SourcesPage() {
  const { data, error, loading, reload } = useResource(() => get<{ items: Source[] }>("/api/v1/sources"), []);
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState(initial);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState<Source | null>(null);
  const [confirmSource, setConfirmSource] = useState<Source | null>(null);
  const create = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      await post("/api/v1/sources", { ...values, homepage_url: null, terms_url: values.terms_url || null, acquisition_method: values.mode === "online" ? "official_api" : "manual_download", allowed_use: "review_only" });
      setOpen(false); setValues(initial); setMessage("来源已登记，默认保持停用"); reload();
    } catch (reason) { setMessage(reason instanceof Error ? reason.message : "登记失败"); } finally { setBusy(false); }
  };
  const toggle = async (source: Source) => {
    setBusy(true); setMessage("");
    try { await post(`/api/v1/sources/${source.id}/${source.enabled ? "disable" : "enable"}`); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "状态修改失败"); } finally { setBusy(false); }
  };
  const markReviewed = async () => {
    if (!review) return; setBusy(true);
    try { await patch(`/api/v1/sources/${review.id}`, { version: review.version, terms_url: review.terms_url || null, mark_reviewed: true }); setReview(null); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "复核失败"); } finally { setBusy(false); }
  };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载来源"} onRetry={reload} />;
  return <><PageHeader eyebrow="Governance" title="数据源与准入" description="登记发布者、用途、条款、个人信息和保留期限。许可未知时只允许人工核验。" actions={<><Button variant="secondary" onClick={reload}><RefreshCw className="h-4 w-4" />刷新</Button><Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />登记来源</Button></>} />
    {message && <div role="status" className="mb-4 rounded-xl bg-mint p-3 text-sm text-pine">{message}</div>}
    <Card className="overflow-hidden">{data.items.length ? <TableRegion label="数据源列表"><table className="data-table"><thead><tr><th>来源</th><th>模式与用途</th><th>许可</th><th>个人信息</th><th>状态</th><th>操作</th></tr></thead><tbody>{data.items.map((source) => <tr key={source.id}>
      <td data-label="来源"><div className="font-semibold">{source.name}</div><div className="mt-1 text-xs text-black/45">{source.publisher}</div></td>
      <td data-label="模式与用途"><Badge>{source.mode}</Badge><div className="mt-1 text-xs text-black/45">{source.allowed_use}</div></td>
      <td data-label="许可"><span className="text-sm">{source.commercial_use}</span><div className="mt-1 text-xs text-black/45">保留 {source.retention_days || "待确认"} 天</div></td>
      <td data-label="个人信息">{source.personal_data}</td><td data-label="状态"><Badge tone={source.enabled ? "green" : "neutral"}>{source.enabled ? "已启用" : "已停用"}</Badge></td>
      <td data-label="操作"><div className="flex flex-wrap gap-2"><Button size="small" variant="secondary" onClick={() => setReview(source)}>复核</Button><Button size="small" variant={source.enabled ? "danger" : "primary"} disabled={busy} onClick={() => source.enabled ? setConfirmSource(source) : toggle(source)}>{source.enabled ? "禁用" : "启用"}</Button></div></td>
    </tr>)}</tbody></table></TableRegion> : <EmptyState title="尚未登记来源" description="先登记合成或文件来源，再上传用户主动取得的文件。" action={<Button onClick={() => setOpen(true)}><Database className="h-4 w-4" />登记来源</Button>} />}</Card>
    <Modal open={open} onClose={() => setOpen(false)} title="登记数据来源" description="来源创建后默认停用，启用时再次执行准入检查。"><form className="grid gap-4 sm:grid-cols-2" onSubmit={create}>
      <Field label="来源名称" htmlFor="source-name"><input id="source-name" className="field" value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} required /></Field>
      <Field label="发布者" htmlFor="source-publisher"><input id="source-publisher" className="field" value={values.publisher} onChange={(e) => setValues({ ...values, publisher: e.target.value })} required /></Field>
      <Field label="模式" htmlFor="source-mode"><select id="source-mode" className="field" value={values.mode} onChange={(e) => setValues({ ...values, mode: e.target.value })}><option value="file">file · 用户文件</option><option value="demo">demo · 合成</option><option value="manual">manual · 人工证据</option><option value="online">online · 官方 API</option></select></Field>
      <Field label="商业许可" htmlFor="source-commercial"><select id="source-commercial" className="field" value={values.commercial_use} onChange={(e) => setValues({ ...values, commercial_use: e.target.value })}><option value="unknown">unknown</option><option value="allowed">allowed</option><option value="restricted">restricted</option><option value="prohibited">prohibited</option></select></Field>
      <div className="sm:col-span-2"><Field label="条款 URL" htmlFor="source-terms"><input id="source-terms" className="field" type="url" placeholder="https://..." value={values.terms_url} onChange={(e) => setValues({ ...values, terms_url: e.target.value })} /></Field></div>
      <Field label="个人信息" htmlFor="source-personal"><select id="source-personal" className="field" value={values.personal_data} onChange={(e) => setValues({ ...values, personal_data: e.target.value })}><option value="none">none</option><option value="possible">possible</option><option value="contains">contains</option></select></Field>
      <Field label="保留天数" htmlFor="source-retention"><input id="source-retention" className="field" type="number" min={1} max={3650} value={values.retention_days} onChange={(e) => setValues({ ...values, retention_days: Number(e.target.value) })} /></Field>
      <label className="flex min-h-11 items-center gap-3 text-sm sm:col-span-2"><input type="checkbox" className="h-5 w-5" checked={values.automation_allowed} onChange={(e) => setValues({ ...values, automation_allowed: e.target.checked })} />条款允许自动化访问</label>
      <div className="flex justify-end gap-2 sm:col-span-2"><Button variant="secondary" onClick={() => setOpen(false)}>取消</Button><Button type="submit" loading={busy}>保存来源</Button></div>
    </form></Modal>
    <Modal open={!!review} onClose={() => setReview(null)} title="条款复核" description={review?.name}><div className="space-y-4"><Field label="条款 URL" htmlFor="review-terms"><input id="review-terms" className="field" value={review?.terms_url || ""} onChange={(e) => review && setReview({ ...review, terms_url: e.target.value })} placeholder="https://..." /></Field><p className="text-sm leading-6 text-black/55">保存会记录复核人和复核时间，并将来源保持停用。完成复核后可重新启用。</p><div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setReview(null)}>取消</Button><Button loading={busy} onClick={markReviewed}>记录复核</Button></div></div></Modal>
    <Modal open={!!confirmSource} onClose={() => setConfirmSource(null)} title={`禁用「${confirmSource?.name || ""}」`} description="禁用后，新上传和同步会立即停止。已有原始记录按来源保留策略处理。"><div className="flex justify-end gap-2"><Button variant="secondary" onClick={() => setConfirmSource(null)}>保持启用</Button><Button variant="danger" onClick={async () => { if (confirmSource) { await toggle(confirmSource); setConfirmSource(null); } }}>确认禁用</Button></div></Modal>
  </>;
}
