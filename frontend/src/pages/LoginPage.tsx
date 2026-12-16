import { ArrowRight, CheckCircle2, LockKeyhole, ShieldCheck, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { post } from "../lib/api";
import type { User } from "../lib/types";
import { Button, Card, Field } from "../components/ui";

export function LoginPage({ user, onLogin }: { user: User | null; onLogin: (user: User) => void }) {
  const [email, setEmail] = useState("admin@example.invalid");
  const [password, setPassword] = useState("DemoPass123!");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try { onLogin(await post<User>("/api/v1/auth/login", { email, password })); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "登录失败"); }
    finally { setBusy(false); }
  };
  return <main className="grid min-h-screen bg-cream lg:grid-cols-[1.05fr_.95fr]">
    <section className="relative hidden overflow-hidden bg-ink p-12 text-white lg:flex lg:flex-col lg:justify-between">
      <div className="absolute -right-28 -top-28 h-96 w-96 rounded-full bg-pine/50 blur-3xl" />
      <div className="relative flex items-center gap-3"><span className="grid h-11 w-11 place-items-center rounded-xl bg-[#b9e4cd] text-pine"><Sparkles /></span><span className="text-xl font-bold">AI Sales</span></div>
      <div className="relative max-w-xl"><div className="mb-5 text-sm font-semibold tracking-[.18em] text-[#b9e4cd]">统一客户池 · 可信增长</div>
        <h1 className="text-5xl font-bold leading-[1.15] tracking-tight">让每条线索有证据，<br />每次触达有边界。</h1>
        <p className="mt-6 text-lg leading-8 text-white/58">把拓客、集客与触达放回同一个事实入口。AI 提供建议，人保留决定。</p></div>
      <div className="relative flex gap-6 text-sm text-white/55"><span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4" />人工审批</span><span className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4" />本地邮件捕获</span></div>
    </section>
    <section className="flex items-center justify-center px-4 py-10 sm:px-8">
      <div className="w-full max-w-md"><div className="mb-8 lg:hidden"><div className="text-3xl font-bold text-pine">AI Sales</div><p className="mt-2 text-black/50">统一客户池与人工审批触达</p></div>
        <Card className="p-6 sm:p-8"><div className="mb-6"><div className="mb-2 flex items-center gap-2 text-sm font-semibold text-pine"><LockKeyhole className="h-4 w-4" />内部工作台</div><h2 className="text-2xl font-bold">登录 AI Sales</h2><p className="mt-2 text-sm text-black/50">使用管理员创建的本地账户</p></div>
          <form className="space-y-5" onSubmit={submit}><Field label="邮箱" htmlFor="login-email"><input id="login-email" className="field" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required /></Field>
            <Field label="密码" htmlFor="login-password"><input id="login-password" className="field" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required /></Field>
            {error && <div role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{error}</div>}
            <Button type="submit" size="large" className="w-full" loading={busy}>登录<ArrowRight className="h-4 w-4" /></Button></form>
          <div className="mt-6 rounded-xl bg-mint/60 p-4 text-xs leading-5 text-pine"><strong>合成演示账户</strong><br />admin@example.invalid · DemoPass123!<br />数据均为虚构，邮件只进入本地捕获服务。</div>
        </Card></div>
    </section>
  </main>;
}
