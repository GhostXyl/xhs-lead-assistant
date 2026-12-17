import {
  Building2, ClipboardCheck, Database, FileInput, FileSpreadsheet, Gauge, Inbox, ListChecks, LogOut,
  Menu, Settings, ShieldBan, Sparkles, ScrollText, UserRoundCheck, Users, X,
} from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { post } from "../lib/api";
import type { User } from "../lib/types";
import { Badge, Button } from "./ui";

const navigation = [
  { to: "/", label: "业务总览", icon: Gauge, end: true },
  { to: "/sources", label: "数据源", icon: Database },
  { to: "/imports", label: "导入中心", icon: FileInput },
  { to: "/companies", label: "企业", icon: Building2 },
  { to: "/leads", label: "线索池", icon: Users },
  { to: "/icp-rules", label: "ICP 配置", icon: ListChecks },
  { to: "/forms", label: "集客表单", icon: FileSpreadsheet },
  { to: "/outreach", label: "触达任务", icon: Inbox },
  { to: "/suppressions", label: "抑制名单", icon: ShieldBan },
  { to: "/rights-requests", label: "权利请求", icon: UserRoundCheck },
  { to: "/settings", label: "系统设置", icon: Settings },
  { to: "/audit", label: "审计日志", icon: ScrollText },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  return <nav aria-label="主导航" className="flex flex-col gap-1">
    {navigation.map(({ to, label, icon: Icon, end }) => <NavLink key={to} to={to} end={end} onClick={onNavigate}
      className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium ${isActive ? "bg-white/12 text-white" : "text-white/62 hover:bg-white/6 hover:text-white"}`}>
      <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />{label}
    </NavLink>)}
  </nav>;
}

function Brand() {
  return <Link to="/" className="flex min-h-12 items-center gap-3 rounded-xl px-2 text-white">
    <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#b9e4cd] text-pine"><Sparkles className="h-5 w-5" /></span>
    <span><span className="block text-lg font-bold tracking-tight">AI Sales</span><span className="block text-[11px] text-white/48">可信数据 · 人工决策</span></span>
  </Link>;
}

export function AppLayout({ user, onLogout }: { user: User; onLogout: () => void }) {
  const drawer = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  useEffect(() => {
    if (!drawer.current) return;
    return () => { if (drawer.current?.open) drawer.current.close(); };
  }, []);
  const openDrawer = () => drawer.current?.showModal();
  const closeDrawer = () => drawer.current?.close();
  const logout = async () => { await post("/api/v1/auth/logout"); onLogout(); navigate("/login"); };
  return <div className="min-h-screen bg-cream lg:grid lg:grid-cols-[252px_minmax(0,1fr)]">
    <aside className="fixed inset-y-0 left-0 z-20 hidden w-[252px] flex-col bg-ink px-4 py-5 lg:flex">
      <div className="mb-7"><Brand /></div><Navigation />
      <div className="mt-auto border-t border-white/10 pt-4 text-xs leading-5 text-white/45">默认离线演示<br />所有触达均需人工审批</div>
    </aside>
    <div className="min-w-0 lg:col-start-2">
      <header className="sticky top-0 z-10 flex min-h-[72px] items-center gap-3 border-b border-black/6 bg-cream/95 px-4 backdrop-blur sm:px-6 lg:px-8">
        <Button variant="ghost" size="small" className="lg:hidden" aria-label="打开导航" aria-controls="mobile-navigation" onClick={openDrawer}><Menu className="h-5 w-5" /></Button>
        <div className="hidden min-w-0 sm:block"><div className="truncate text-sm font-semibold">{user.email}</div><div className="text-xs text-black/45">角色：{user.role}</div></div>
        <div className="ml-auto flex items-center gap-2 overflow-x-auto">
          <span className="hidden md:inline-flex"><Badge tone="green">数据 demo</Badge></span>
          <span className="hidden md:inline-flex"><Badge>测试生成器</Badge></span>
          <span className="hidden sm:inline-flex"><Badge tone="blue">本地捕获</Badge></span>
          <Button variant="ghost" size="small" onClick={logout} aria-label="退出登录"><LogOut className="h-4 w-4" /><span className="hidden sm:inline">退出</span></Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[1500px] min-w-0 px-4 py-6 sm:px-6 lg:px-8 lg:py-8"><Outlet context={user} /></main>
    </div>
    <dialog ref={drawer} id="mobile-navigation" className="drawer-dialog" aria-label="移动端导航" onClose={closeDrawer}
      onClick={(event) => { if (event.target === drawer.current) closeDrawer(); }}>
      <div className="drawer-sheet p-4">
        <div className="mb-6 flex items-center justify-between gap-2"><Brand /><Button variant="ghost" size="small" className="text-white/70" aria-label="关闭导航" autoFocus onClick={closeDrawer}><X className="h-5 w-5" /></Button></div>
        <Navigation onNavigate={closeDrawer} />
        <div className="mt-6 border-t border-white/10 pt-5"><Badge tone="green">真实外发关闭</Badge></div>
      </div>
    </dialog>
  </div>;
}

export function PublicLayout({ children }: { children: ReactNode }) {
  return <div className="public-shell"><header className="mx-auto flex max-w-5xl items-center gap-3 px-5 py-6"><span className="grid h-10 w-10 place-items-center rounded-xl bg-pine text-white"><ClipboardCheck className="h-5 w-5" /></span><div><div className="font-bold">AI Sales</div><div className="text-xs text-black/45">安全、透明的在线沟通</div></div></header><main className="mx-auto max-w-3xl px-4 pb-16 pt-4">{children}</main></div>;
}
