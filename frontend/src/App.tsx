import { useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppLayout } from "./components/AppLayout";
import { Loading } from "./components/ui";
import { get } from "./lib/api";
import type { User } from "./lib/types";
import { AuditPage, RightsPage, SettingsPage, SuppressionsPage } from "./pages/AdminPages";
import { CompaniesPage, CompanyDetailPage } from "./pages/CompaniesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FormsPage, FormSubmissionsPage } from "./pages/FormsPage";
import { ImportsPage } from "./pages/ImportsPage";
import { LeadsPage, RulesPage } from "./pages/LeadsPage";
import { LoginPage } from "./pages/LoginPage";
import { OutreachDetailPage, OutreachPage } from "./pages/OutreachPage";
import { PublicFormPage, RightsRequestPage, UnsubscribePage } from "./pages/PublicPages";
import { SourcesPage } from "./pages/SourcesPage";

export default function App() {
  const location = useLocation();
  const isPublic = location.pathname.startsWith("/f/") || location.pathname === "/unsubscribe" || location.pathname === "/rights";
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!isPublic);
  useEffect(() => {
    if (isPublic) { setLoading(false); return; }
    get<User>("/api/v1/auth/me").then(setUser).catch(() => setUser(null)).finally(() => setLoading(false));
  }, [isPublic]);
  useEffect(() => { const expire = () => setUser(null); window.addEventListener("auth-expired", expire); return () => window.removeEventListener("auth-expired", expire); }, []);
  if (isPublic) return <Routes><Route path="/f/:slug" element={<PublicFormPage />} /><Route path="/unsubscribe" element={<UnsubscribePage />} /><Route path="/rights" element={<RightsRequestPage />} /></Routes>;
  if (loading) return <div className="grid min-h-screen place-items-center"><Loading label="正在恢复安全会话" /></div>;
  return <Routes><Route path="/login" element={<LoginPage user={user} onLogin={setUser} />} />
    <Route element={user ? <AppLayout user={user} onLogout={() => setUser(null)} /> : <Navigate to="/login" replace />}>
      <Route path="/" element={<DashboardPage />} /><Route path="/sources" element={<SourcesPage />} /><Route path="/imports" element={<ImportsPage />} />
      <Route path="/companies" element={<CompaniesPage />} /><Route path="/companies/:id" element={<CompanyDetailPage />} /><Route path="/leads" element={<LeadsPage />} /><Route path="/icp-rules" element={<RulesPage />} />
      <Route path="/forms" element={<FormsPage />} /><Route path="/forms/:id/submissions" element={<FormSubmissionsPage />} /><Route path="/outreach" element={<OutreachPage />} /><Route path="/outreach/:id" element={<OutreachDetailPage />} />
      <Route path="/suppressions" element={<SuppressionsPage />} /><Route path="/rights-requests" element={<RightsPage />} /><Route path="/settings" element={<SettingsPage />} /><Route path="/audit" element={<AuditPage />} />
    </Route><Route path="*" element={<Navigate to={user ? "/" : "/login"} replace />} /></Routes>;
}
