import { FileCheck2, Play, RefreshCw, UploadCloud } from "lucide-react";
import { useEffect, useState } from "react";
import { Button, Card, EmptyState, ErrorState, Field, Loading, PageHeader, StatusBadge } from "../components/ui";
import { get, idempotency, post, put, upload } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Dict, ImportBatch, Source } from "../lib/types";

const candidates = ["source_record_id", "legal_name", "country_code", "region", "qualification", "website", "contact_name", "contact_email", "identifier_scheme", "identifier_value"];
const chineseMap: Dict = { "序号": "source_record_id", "企业名称": "legal_name", "所在区": "region", "名单批次": "qualification" };

export function ImportsPage() {
  const { data, error, loading, reload, setData } = useResource(() => Promise.all([get<{ items: ImportBatch[] }>("/api/v1/imports"), get<{ items: Source[] }>("/api/v1/sources")]).then(([batches, sources]) => ({ batches: batches.items, sources: sources.items })), []);
  const [file, setFile] = useState<File | null>(null);
  const [sourceId, setSourceId] = useState("");
  const [selected, setSelected] = useState<ImportBatch | null>(null);
  const [preview, setPreview] = useState<Dict | null>(null);
  const [mapping, setMapping] = useState("{}");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!selected) { setPreview(null); return; }
    get<Dict>(`/api/v1/imports/${selected.id}/preview`).then((result) => {
      setPreview(result);
      if (!Object.keys(selected.mapping || {}).length) {
        const auto: Dict = {};
        for (const header of result.headers) if (candidates.includes(header) || chineseMap[header]) auto[header] = chineseMap[header] || header;
        setMapping(JSON.stringify(auto, null, 2));
      } else setMapping(JSON.stringify(selected.mapping, null, 2));
    }).catch((reason) => setMessage(reason instanceof Error ? reason.message : "预览失败"));
  }, [selected?.id]);
  useEffect(() => {
    if (!data?.batches.some((batch) => ["queued", "running"].includes(batch.status))) return;
    const timer = window.setInterval(async () => {
      const fresh = await get<{ items: ImportBatch[] }>("/api/v1/imports");
      setData((current) => current ? { ...current, batches: fresh.items } : current);
      if (selected) {
        const current = fresh.items.find((batch) => batch.id === selected.id);
        if (current) setSelected(current);
      }
    }, 1800);
    return () => window.clearInterval(timer);
  }, [data?.batches, selected?.id]);
  const uploadFile = async () => {
    if (!file || !(sourceId || data?.sources[0]?.id)) { setMessage("请选择来源和文件"); return; }
    setBusy(true); setMessage("");
    try { const form = new FormData(); form.set("source_id", sourceId || data!.sources[0].id); form.set("file", file); const batch = await upload<ImportBatch>("/api/v1/imports", form); setSelected(batch); setFile(null); setMessage("文件已上传，检查预览和字段映射后开始导入"); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "上传失败"); } finally { setBusy(false); }
  };
  const saveMapping = async () => {
    if (!selected) return; setBusy(true);
    try { const updated = await put<ImportBatch>(`/api/v1/imports/${selected.id}/mapping`, { version: selected.version, mapping: JSON.parse(mapping) }); setSelected(updated); setMessage("字段映射已保存"); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "映射无效"); } finally { setBusy(false); }
  };
  const start = async () => {
    if (!selected) return; setBusy(true);
    try { await post(`/api/v1/imports/${selected.id}/start`, undefined, idempotency()); setSelected({ ...selected, status: "queued" }); setMessage("导入任务已写入 Outbox，worker 正在处理"); reload(); }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : "入队失败"); } finally { setBusy(false); }
  };
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载导入中心"} onRetry={reload} />;
  return <><PageHeader eyebrow="Evidence pipeline" title="文件导入" description="仅解析用户主动上传的 CSV、XLSX、DOCX。原始行不可变，证据可回到工作表、表格和行号。" actions={<Button variant="secondary" onClick={reload}><RefreshCw className="h-4 w-4" />刷新</Button>} />
    <div className="grid gap-5 xl:grid-cols-[380px_minmax(0,1fr)]"><div className="space-y-5"><Card className="p-5"><h2 className="mb-4 font-bold">上传新批次</h2><div className="space-y-4"><Field label="数据来源" htmlFor="import-source"><select id="import-source" className="field" value={sourceId || data.sources[0]?.id || ""} onChange={(e) => setSourceId(e.target.value)}>{data.sources.map((source) => <option key={source.id} value={source.id} disabled={!source.enabled}>{source.name}{source.enabled ? "" : "（停用）"}</option>)}</select></Field>
      <Field label="选择 CSV、XLSX 或 DOCX" htmlFor="import-file"><input id="import-file" className="field h-auto py-3" type="file" accept=".csv,.xlsx,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} /></Field>
      <Button className="w-full" loading={busy} onClick={uploadFile}><UploadCloud className="h-4 w-4" />上传并预检</Button></div></Card>
      <Card className="p-5"><h2 className="mb-4 font-bold">导入批次</h2>{data.batches.length ? <div className="space-y-2">{data.batches.map((batch) => <button key={batch.id} className={`min-h-16 w-full rounded-xl border p-3 text-left ${selected?.id === batch.id ? "border-pine bg-mint/30" : "border-black/6 hover:bg-black/2"}`} onClick={() => { setSelected(batch); setMapping(JSON.stringify(batch.mapping, null, 2)); }}><div className="flex items-center justify-between gap-2"><span className="truncate text-sm font-semibold">{batch.original_filename}</span><StatusBadge status={batch.status} /></div><div className="mt-1 text-xs text-black/45">版本 {batch.version} · {batch.counts?.created ?? 0} 条原始记录</div></button>)}</div> : <EmptyState title="暂无批次" description="上传第一份合成或官方文件。" />}</Card></div>
      <Card className="min-w-0 p-5 sm:p-6">{selected ? <><div className="mb-5 flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-bold">{selected.original_filename}</h2><p className="mt-1 break-all font-mono text-xs text-black/45">SHA-256 {selected.file_sha256}</p></div><StatusBadge status={selected.status} /></div>
        {message && <div role="status" className="mb-4 rounded-xl bg-mint p-3 text-sm text-pine">{message}</div>}
        {preview && <div className="mb-5"><h3 className="mb-2 text-sm font-semibold">有限样例（联系点已脱敏）</h3><div className="max-h-52 overflow-auto rounded-xl bg-[#f1f3ee] p-3"><pre className="whitespace-pre-wrap break-all font-mono text-xs leading-5">{JSON.stringify(preview.rows, null, 2)}</pre></div></div>}
        <Field label="字段映射 JSON" htmlFor="import-mapping" hint="多个源列映射到同一目标时，优先保留第一个非空值。"><textarea id="import-mapping" className="field min-h-64 font-mono text-xs" value={mapping} onChange={(e) => setMapping(e.target.value)} spellCheck={false} /></Field>
        <div className="mt-4 flex flex-wrap justify-end gap-2"><Button variant="secondary" loading={busy} onClick={saveMapping}><FileCheck2 className="h-4 w-4" />保存映射</Button><Button disabled={selected.status !== "mapped"} loading={busy} onClick={start}><Play className="h-4 w-4" />开始导入</Button></div>
        {!!selected.errors?.length && <div className="mt-5 rounded-xl bg-amber-50 p-4"><h3 className="font-semibold text-amber-900">错误报告</h3><pre className="mt-2 whitespace-pre-wrap text-xs text-amber-800">{JSON.stringify(selected.errors, null, 2)}</pre></div>}
        {selected.status === "completed" && <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">{Object.entries(selected.counts).map(([key, value]) => <div key={key} className="rounded-xl bg-mint/45 p-3"><div className="text-xl font-bold">{String(value)}</div><div className="text-xs text-black/45">{key}</div></div>)}</div>}
      </> : <EmptyState title="选择或上传一个批次" description="预览、映射、错误报告和证据计数会显示在这里。" />}</Card></div>
  </>;
}
