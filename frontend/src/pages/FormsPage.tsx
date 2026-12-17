import { Copy, ExternalLink, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useOutletContext, useParams } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorState, Field, Loading, Modal, PageHeader, StatusBadge, TableRegion } from "../components/ui";
import { get, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Dict, FormRecord, Source, User } from "../lib/types";

const defaultFields = [{ name: "name", type: "text", label: "姓名", required: true }, { name: "company", type: "company", label: "企业", required: true }, { name: "email", type: "email", label: "邮箱", required: true }, { name: "phone", type: "phone", label: "电话", required: false }, { name: "message", type: "textarea", label: "咨询内容", required: true }];
const defaultNotice = "处理者：AI Sales 合成演示组织，联系方式 privacy@example.invalid。处理目的：回应主动询价及用户单独选择的更新订阅。处理方式：在线表单收集、存储和人工跟进。字段：姓名、企业、邮箱、电话和留言。保存期限：30 天。您可以通过权利入口行使查阅、更正、删除和撤回权利。";

export function FormsPage() {
  const { role } = useOutletContext<User>();
  const canEdit = ["admin", "operator"].includes(role);
  const { data, error, loading, reload } = useResource(() => Promise.all([get<{ items: FormRecord[] }>("/api/v1/forms"), canEdit ? get<{ items: Source[] }>("/api/v1/sources") : Promise.resolve({ items: [] })]).then(([forms, sources]) => ({ forms: forms.items, sources: sources.items })), [canEdit]);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [values, setValues] = useState({ name: "产品咨询", slug: "product-inquiry", notice_version: "notice-v1", notice_text: defaultNotice, fields: JSON.stringify(defaultFields, null, 2) });
  const create = async (event: FormEvent) => { event.preventDefault(); try { await post("/api/v1/forms", { ...values, fields: JSON.parse(values.fields), source_id: data!.sources.find((source) => source.enabled)?.id, settings: { success_message: "已收到您的咨询" } }); setOpen(false); reload(); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "创建失败"); } };
  const copy = async (slug: string) => { const url = `${location.origin}/f/${slug}`; try { await navigator.clipboard.writeText(url); setMessage(`公开地址已复制：${url}`); } catch { setMessage(`公开地址：${url}`); } };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载表单"} onRetry={reload} />;
  return <><PageHeader eyebrow="Inbound" title="集客表单" description="发布版本固定字段 Schema 与告知文本。主动询价和更新订阅分别记录，不捆绑扩大目的。" actions={canEdit ? <Button onClick={() => setOpen(true)}><Plus className="h-4 w-4" />创建表单</Button> : undefined} />
    {message && <div role="status" className="mb-4 break-all rounded-xl bg-mint p-3 text-sm text-pine">{message}</div>}<div className="grid gap-4 lg:grid-cols-2">{data.forms.map((form) => <Card key={form.id} className="p-5"><div className="flex items-start justify-between gap-3"><div><h2 className="text-lg font-bold">{form.name}</h2><p className="mt-1 text-sm text-black/45">/{form.slug} · 版本 {form.version}</p></div><StatusBadge status={form.status} /></div><div className="mt-4 flex flex-wrap gap-2"><Badge>{form.fields.length} 个字段</Badge><Badge>{form.notice_version}</Badge></div><p className="mt-4 line-clamp-3 text-sm leading-6 text-black/55">{form.notice_text}</p><div className="mt-5 flex flex-wrap gap-2">{form.status === "draft" && canEdit ? <Button size="small" onClick={async () => { await post(`/api/v1/forms/${form.id}/publish`); reload(); }}>发布表单</Button> : <><Button size="small" variant="secondary" onClick={() => copy(form.slug)}><Copy className="h-3 w-3" />复制公开 URL</Button><Link className="inline-flex min-h-9 items-center gap-1 rounded-lg px-3 text-xs font-semibold text-pine" to={`/f/${form.slug}`} target="_blank"><ExternalLink className="h-3 w-3" />预览</Link></>}<Link className="inline-flex min-h-9 items-center rounded-lg px-3 text-xs font-semibold text-pine" to={`/forms/${form.id}/submissions`}>提交记录</Link></div></Card>)}</div>
    <Modal open={open} onClose={() => setOpen(false)} title="创建集客表单" description="保存后先检查草稿，再发布固定版本。" wide><form className="space-y-4" onSubmit={create}><div className="grid gap-4 sm:grid-cols-2"><Field label="表单名称" htmlFor="form-name"><input id="form-name" className="field" value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} /></Field><Field label="公开 Slug" htmlFor="form-slug"><input id="form-slug" className="field" value={values.slug} onChange={(e) => setValues({ ...values, slug: e.target.value })} /></Field></div><Field label="告知版本" htmlFor="form-notice-version"><input id="form-notice-version" className="field" value={values.notice_version} onChange={(e) => setValues({ ...values, notice_version: e.target.value })} /></Field><Field label="字段 Schema" htmlFor="form-fields"><textarea id="form-fields" className="field min-h-56 font-mono text-xs" value={values.fields} onChange={(e) => setValues({ ...values, fields: e.target.value })} /></Field><Field label="告知文本" htmlFor="form-notice"><textarea id="form-notice" className="field min-h-44" value={values.notice_text} onChange={(e) => setValues({ ...values, notice_text: e.target.value })} /></Field><div className="flex justify-end"><Button type="submit">保存草稿</Button></div></form></Modal>
  </>;
}

export function FormSubmissionsPage() {
  const { id = "" } = useParams();
  const { data, error, loading, reload } = useResource(() => get<{ items: Dict[] }>(`/api/v1/forms/${id}/submissions`), [id]);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载提交"} onRetry={reload} />;
  return <><PageHeader eyebrow="Inbound records" title="提交记录" description="原始提交不可变；列表默认脱敏，处理目的与告知哈希同时展示。" /><Card className="overflow-hidden">{data.items.length ? <TableRegion label="表单提交记录"><table className="data-table"><thead><tr><th>提交内容</th><th>实际选择</th><th>处理目的</th><th>告知版本</th><th>状态</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td data-label="提交内容"><pre className="max-w-md whitespace-pre-wrap break-all font-mono text-xs">{JSON.stringify(item.values, null, 2)}</pre></td><td data-label="实际选择"><span className="text-xs">{JSON.stringify(item.consent)}</span></td><td data-label="处理目的"><Badge tone="green">{item.processing.purpose}</Badge><div className="mt-1 text-xs text-black/40">{item.processing.basis_type}</div></td><td data-label="告知版本"><span className="text-sm">{item.processing.notice_version}</span><div className="mt-1 break-all font-mono text-[11px] text-black/35">{item.processing.notice_text_hash}</div></td><td data-label="状态"><StatusBadge status={item.status} /></td></tr>)}</tbody></table></TableRegion> : <EmptyState title="暂无提交" description="公开表单收到主动留资后会显示在这里。" />}</Card></>;
}
