import { ArrowRight, Building2, ClipboardCheck, Inbox, MailCheck, ShieldBan, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, EmptyState, ErrorState, Loading, PageHeader, StatusBadge } from "../components/ui";
import { get } from "../lib/api";
import { useResource } from "../lib/hooks";
import type { Summary } from "../lib/types";

const cards = [
  { key: "companies", label: "统一企业", to: "/companies", icon: Building2, note: "证据与来源可追溯" },
  { key: "leads", label: "活跃线索", to: "/leads", icon: Users, note: "候选仍需人工确认" },
  { key: "submissions", label: "集客提交", to: "/forms", icon: ClipboardCheck, note: "目的与告知版本一致" },
  { key: "pending_review", label: "待审批", to: "/outreach", icon: Inbox, note: "内容哈希绑定审批" },
  { key: "local_deliveries", label: "本地投递", to: "/outreach", icon: MailCheck, note: "仅 Mailpit 捕获" },
  { key: "suppressions", label: "活跃抑制", to: "/suppressions", icon: ShieldBan, note: "发送前强制检查" },
] as const;

export function DashboardPage() {
  const { data, error, loading, reload } = useResource(() => get<Summary>("/api/v1/dashboard/summary"), []);
  if (loading) return <Loading />;
  if (error || !data) return <ErrorState message={error || "无法加载总览"} onRetry={reload} />;
  return <><PageHeader eyebrow="Workspace" title="业务总览" description="从真实数据库聚合的统一客户池。默认数据、模型与邮件全部离线。" actions={<Link className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-pine px-4 text-sm font-semibold text-white" to="/imports">开始导入<ArrowRight className="h-4 w-4" /></Link>} />
    <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{cards.map(({ key, label, to, icon: Icon, note }) => <Link to={to} key={key} className="panel group p-5 hover:-translate-y-0.5 hover:border-pine/20">
      <div className="flex items-start justify-between"><span className="grid h-11 w-11 place-items-center rounded-xl bg-mint text-pine"><Icon className="h-5 w-5" /></span><ArrowRight className="h-4 w-4 text-black/25 group-hover:text-pine" /></div>
      <div className="mt-5 text-3xl font-bold tracking-tight">{data[key]}</div><div className="mt-1 font-semibold">{label}</div><div className="mt-1 text-xs text-black/45">{note}</div></Link>)}</div>
    <Card className="p-5 sm:p-6"><div className="mb-5 flex items-center justify-between"><div><h2 className="text-lg font-bold">最近触达任务</h2><p className="mt-1 text-sm text-black/45">状态来自任务表，本地投递不代表现实送达</p></div><Link to="/outreach" className="text-sm font-semibold text-pine">查看全部</Link></div>
      {data.recent_tasks.length ? <div className="space-y-3">{data.recent_tasks.map((task) => <Link to={`/outreach/${task.id}`} key={task.id} className="flex min-h-14 items-center gap-3 rounded-xl border border-black/5 px-4 py-3 hover:bg-mint/20"><span className="min-w-0 flex-1 truncate text-sm font-medium">{task.subject || "草稿生成中"}</span><StatusBadge status={task.status} /></Link>)}</div> : <EmptyState title="还没有触达任务" description="从合格线索创建测试草稿，提交人工审批后即可本地投递。" />}</Card>
  </>;
}
