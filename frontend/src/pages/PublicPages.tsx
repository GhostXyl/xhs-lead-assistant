import { CheckCircle2, FileText, ShieldCheck } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { PublicLayout } from "../components/AppLayout";
import { Button, Card, ErrorState, Field, Loading } from "../components/ui";
import { get, post } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Dict } from "../lib/types";

function renderFieldInput(field: Dict, values: Dict, setValues: (values: Dict) => void) {
  const id = `public-${field.name}`;
  if (field.type === "select") return <select id={id} className="field" required={field.required} value={values[field.name] || ""} onChange={(e) => setValues({ ...values, [field.name]: e.target.value })}><option value="">请选择</option>{(field.options || []).map((option: string) => <option key={option} value={option}>{option}</option>)}</select>;
  if (field.type === "multiselect") return <select id={id} className="field min-h-28" multiple required={field.required} value={values[field.name] || []} onChange={(e) => setValues({ ...values, [field.name]: Array.from(e.target.selectedOptions, (option) => option.value) })}>{(field.options || []).map((option: string) => <option key={option} value={option}>{option}</option>)}</select>;
  if (field.type === "checkbox") return <input id={id} className="h-5 w-5" type="checkbox" required={field.required} checked={Boolean(values[field.name])} onChange={(e) => setValues({ ...values, [field.name]: e.target.checked })} />;
  if (field.type === "textarea") return <textarea id={id} className="field min-h-32" required={field.required} value={values[field.name] || ""} onChange={(e) => setValues({ ...values, [field.name]: e.target.value })} />;
  return <input id={id} className="field" type={field.type === "email" ? "email" : field.type === "phone" ? "tel" : "text"} required={field.required} value={values[field.name] || ""} onChange={(e) => setValues({ ...values, [field.name]: e.target.value })} />;
}

export function PublicFormPage() {
  const { slug = "" } = useParams();
  const { data: form, error, loading } = useResource(() => get<Dict>(`/api/public/v1/forms/${slug}`), [slug]);
  const [values, setValues] = useState<Dict>({});
  const [consent, setConsent] = useState({ requested_followup: false, marketing_updates: false });
  const [website, setWebsite] = useState("");
  const [success, setSuccess] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const dedupe = useRef(crypto.randomUUID());
  if (loading) return <PublicLayout><Loading /></PublicLayout>;
  if (error || !form) return <PublicLayout><ErrorState message="表单不可用或已停止发布" /></PublicLayout>;
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setMessage("");
    try { await post(`/api/public/v1/forms/${slug}/submissions`, { values, notice_version: form.notice_version, consent, dedupe_key: dedupe.current, website }); setSuccess(form.success_message); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "提交失败，请稍后重试"); }
    finally { setBusy(false); }
  };
  return <PublicLayout>{success ? <Card className="p-8 text-center sm:p-12"><CheckCircle2 className="mx-auto h-12 w-12 text-pine" /><h1 className="mt-5 text-2xl font-bold">{success}</h1><p className="mt-3 text-sm leading-6 text-black/50">我们会按您在提交时选择的目的处理。本页面不会显示内部线索或联系人编号。</p></Card> : <Card className="overflow-hidden"><div className="bg-ink px-6 py-7 text-white sm:px-8"><div className="mb-3 flex items-center gap-2 text-sm text-[#b9e4cd]"><FileText className="h-4 w-4" />已发布表单 · {form.notice_version}</div><h1 className="text-3xl font-bold">{form.name}</h1><p className="mt-3 text-sm leading-6 text-white/55">请阅读告知并选择实际需要的目的。带 * 的字段为必填项。</p></div>
    <form className="space-y-5 p-6 sm:p-8" onSubmit={submit}>{form.fields.map((field: Dict) => <Field key={field.name} label={`${field.label}${field.required ? " *" : ""}`} htmlFor={`public-${field.name}`}>{renderFieldInput(field, values, setValues)}</Field>)}
      <div className="rounded-2xl bg-mint/45 p-4"><div className="mb-3 flex items-center gap-2 text-sm font-semibold text-pine"><ShieldCheck className="h-4 w-4" />后续处理目的</div><label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm"><input className="mt-0.5 h-5 w-5" type="checkbox" checked={consent.requested_followup} onChange={(e) => setConsent({ ...consent, requested_followup: e.target.checked })} /><span><strong>回应本次咨询</strong><span className="mt-1 block text-xs leading-5 text-black/50">仅用于与这条主动询价直接相关的后续回复。</span></span></label><label className="mt-2 flex min-h-11 cursor-pointer items-start gap-3 text-sm"><input className="mt-0.5 h-5 w-5" type="checkbox" checked={consent.marketing_updates} onChange={(e) => setConsent({ ...consent, marketing_updates: e.target.checked })} /><span><strong>单独订阅产品更新</strong><span className="mt-1 block text-xs leading-5 text-black/50">可独立选择，不影响本次咨询的回应。</span></span></label></div>
      <details className="rounded-xl border border-black/6 p-4"><summary className="cursor-pointer text-sm font-semibold">查看完整处理告知</summary><p className="preserve mt-3 text-sm leading-6 text-black/55">{form.notice_text}</p></details>
      <Link to={form.rights_url || "/rights"} className="inline-flex min-h-11 items-center text-sm font-semibold text-pine">需要查阅、更正或删除？提交权利请求</Link>
      <div className="sr-only" aria-hidden="true"><label htmlFor="public-website">网站</label><input id="public-website" tabIndex={-1} autoComplete="off" value={website} onChange={(e) => setWebsite(e.target.value)} /></div>
      {message && <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}<Button type="submit" size="large" className="w-full" loading={busy} disabled={!consent.requested_followup && !consent.marketing_updates}>提交咨询</Button>
    </form></Card>}</PublicLayout>;
}

export function UnsubscribePage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [success, setSuccess] = useState(false);
  const [message, setMessage] = useState("");
  const submit = async () => { try { await post("/api/public/v1/unsubscribe", { token }); setSuccess(true); } catch (reason) { setMessage(reason instanceof Error ? reason.message : "退订链接无效"); } };
  return <PublicLayout><Card className="p-7 sm:p-10">{success ? <div className="text-center"><CheckCircle2 className="mx-auto h-12 w-12 text-pine" /><h1 className="mt-4 text-2xl font-bold">退订请求已处理</h1><p className="mt-3 text-sm text-black/50">系统已创建抑制记录并取消未发送任务。重复提交不会产生额外影响。</p></div> : <><h1 className="text-2xl font-bold">确认不再接收后续邮件</h1><p className="mt-3 text-sm leading-6 text-black/50">您无需提供其他个人信息。确认后，该联系点会进入活跃抑制名单。</p>{message && <div role="alert" className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}<Button variant="danger" size="large" className="mt-6 w-full" disabled={!token} onClick={submit}>确认退订</Button></>}</Card></PublicLayout>;
}


export function RightsRequestPage() {
  const [params] = useSearchParams();
  const publicId = params.get("org") || "";
  const [email, setEmail] = useState("");
  const [correctionName, setCorrectionName] = useState("");
  const [requestType, setRequestType] = useState("access");
  const [success, setSuccess] = useState(false);
  const [message, setMessage] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try { await post("/api/public/v1/rights-requests", { email, request_type: requestType, public_id: publicId, correction: requestType === "correction" ? { full_name: correctionName } : null }); setSuccess(true); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "提交失败"); }
  };
  return <PublicLayout><Card className="p-7 sm:p-9">{success ? <div className="text-center"><CheckCircle2 className="mx-auto h-12 w-12 text-pine" /><h1 className="mt-4 text-2xl font-bold">权利请求已受理</h1><p className="mt-3 text-sm leading-6 text-black/50">后续需要完成身份核验。公开页面不会显示内部请求编号或其他主体信息。</p></div> : <><h1 className="text-2xl font-bold">个人信息权利请求</h1><p className="mt-3 text-sm leading-6 text-black/50">仅填写用于核验和回复的最小必要信息。处理前会核验请求人身份，防止冒名查阅或删除。</p><form className="mt-6 space-y-5" onSubmit={submit}><Field label="联系邮箱" htmlFor="rights-email"><input id="rights-email" className="field" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>{requestType === "correction" && <Field label="更正后的姓名" htmlFor="rights-correction-name"><input id="rights-correction-name" className="field" value={correctionName} onChange={(e) => setCorrectionName(e.target.value)} required /></Field>}<Field label="请求类型" htmlFor="rights-type"><select id="rights-type" className="field" value={requestType} onChange={(e) => setRequestType(e.target.value)}><option value="access">查阅</option><option value="correction">更正</option><option value="deletion">删除</option><option value="withdrawal">撤回同意</option><option value="restriction">限制处理</option></select></Field>{message && <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{message}</div>}<Button type="submit" size="large" className="w-full" disabled={!publicId}>提交权利请求</Button></form></>}</Card></PublicLayout>;
}
