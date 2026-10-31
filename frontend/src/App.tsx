import type { ReactElement } from "react";
import { Shell } from "./components/Shell";
import { useAuth } from "./lib/auth";
import { match, useRoute } from "./lib/router";
import { LoginPage } from "./pages/Login";
import { AwarenessPage, BelagaviAlertsPage, ResourcesPage } from "./pages/public/Learn";
import { ReportPage } from "./pages/public/Report";
import { PublicSearchPage, StatusPage } from "./pages/public/Status";
import { VerifyPage } from "./pages/public/Verify";
import { AlertsPage } from "./pages/staff/Alerts";
import { AuditPage, UsersPage } from "./pages/staff/Admin";
import { CaseDetailPage } from "./pages/staff/CaseDetail";
import { CasesPage } from "./pages/staff/Cases";
import { DashboardPage } from "./pages/staff/Dashboard";
import { EvidenceVaultPage } from "./pages/staff/Evidence";
import { ItemPage } from "./pages/staff/Item";
import { MLPage } from "./pages/staff/ML";
import { QueuePage } from "./pages/staff/Queue";
import { ReportsPage } from "./pages/staff/Reports";
import { RulesPage } from "./pages/staff/Rules";
import { SecurityPage } from "./pages/staff/Security";
import { StaffSearchPage } from "./pages/staff/Search";
import { SourcesPage } from "./pages/staff/Sources";
import { WatchlistPage } from "./pages/staff/Watchlist";

type Route = [string, (p: Record<string, string>) => ReactElement, boolean?];

const ROUTES: Route[] = [
  ["/", () => <VerifyPage />],
  ["/report", () => <ReportPage />],
  ["/status", () => <StatusPage />],
  ["/awareness", () => <AwarenessPage />],
  ["/alerts", () => <BelagaviAlertsPage />],
  ["/resources", () => <ResourcesPage />],
  ["/search", () => <PublicSearchPage />],
  ["/staff", () => <DashboardPage />, true],
  ["/staff/queue", () => <QueuePage />, true],
  ["/staff/item/:id", (p) => <ItemPage id={Number(p.id)} />, true],
  ["/staff/cases", () => <CasesPage />, true],
  ["/staff/case/:id", (p) => <CaseDetailPage id={Number(p.id)} />, true],
  ["/staff/evidence", () => <EvidenceVaultPage />, true],
  ["/staff/alerts", () => <AlertsPage />, true],
  ["/staff/reports", () => <ReportsPage />, true],
  ["/staff/sources", () => <SourcesPage />, true],
  ["/staff/watchlist", () => <WatchlistPage />, true],
  ["/staff/rules", () => <RulesPage />, true],
  ["/staff/ml", () => <MLPage />, true],
  ["/staff/users", () => <UsersPage />, true],
  ["/staff/audit", () => <AuditPage />, true],
  ["/staff/security", () => <SecurityPage />, true],
  ["/staff/search", () => <StaffSearchPage />, true],
];

export default function App() {
  const { path } = useRoute();
  const { isStaff } = useAuth();

  if (path === "/login") return <LoginPage />;

  for (const [pattern, render, staffOnly] of ROUTES) {
    const params = match(pattern, path);
    if (!params) continue;
    if (staffOnly && !isStaff) return <LoginPage next={path} />;
    return <Shell path={path}>{render(params)}</Shell>;
  }
  return (
    <Shell path={path}>
      <div className="py-20 text-center">
        <h1 className="text-2xl font-bold text-slate-900">Page not found</h1>
        <a className="mt-3 inline-block text-sm font-semibold text-indigo-600" href="#/">Go to the home page</a>
      </div>
    </Shell>
  );
}
