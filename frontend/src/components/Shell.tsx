import { useEffect, useState, type ReactNode } from "react";
import {
  Bell, BookOpen, Briefcase, Database, Eye, FileText, FileWarning, Inbox, KeyRound, Layers, LayoutDashboard,
  LogIn, LogOut, MapPin, Menu, Radio, Search, Shield, ShieldAlert, ShieldCheck, Sliders, Users, Vault, X, ClipboardList,
} from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { navigate } from "../lib/router";

export const BRAND = "ScamCheck Belagavi";

type NavItem = { to: string; label: string; icon: typeof Shield; admin?: boolean; ml?: boolean; badge?: number };

const PUBLIC: NavItem[] = [
  { to: "/", label: "Verify a Message", icon: ShieldAlert },
  { to: "/report", label: "Report a Scam", icon: FileWarning },
  { to: "/status", label: "Track a Report", icon: ClipboardList },
  { to: "/awareness", label: "Scam Awareness", icon: BookOpen },
  { to: "/alerts", label: "Belagavi Alerts", icon: MapPin },
  { to: "/resources", label: "Trusted Resources", icon: ShieldCheck },
  { to: "/search", label: "Search Reports", icon: Search },
];

const STAFF: NavItem[] = [
  { to: "/staff", label: "Dashboard", icon: LayoutDashboard },
  { to: "/staff/queue", label: "Review Queue", icon: Inbox },
  { to: "/staff/cases", label: "Investigations", icon: Briefcase },
  { to: "/staff/evidence", label: "Evidence Vault", icon: Vault },
  { to: "/staff/alerts", label: "Alerts", icon: Bell },
  { to: "/staff/reports", label: "Citizen Reports", icon: FileText },
  { to: "/staff/sources", label: "Monitoring", icon: Radio },
  { to: "/staff/watchlist", label: "Watchlist", icon: Eye },
  { to: "/staff/rules", label: "Detection Rules", icon: Sliders },
  { to: "/staff/ml", label: "ML Evaluation", icon: Layers },
  { to: "/staff/users", label: "Users", icon: Users, admin: true },
  { to: "/staff/audit", label: "Audit Logs", icon: Database, admin: true },
  { to: "/staff/security", label: "My Security", icon: KeyRound },
];

function isActive(to: string, path: string) {
  if (to === "/" || to === "/staff") return path === to;
  if (to === "/staff/cases") return path.startsWith("/staff/case");
  if (to === "/staff/queue") return path.startsWith("/staff/queue") || path.startsWith("/staff/item");
  return path.startsWith(to);
}

function NavList({ title, items, path, onGo }: { title: string; items: NavItem[]; path: string; onGo: () => void }) {
  return (
    <div className="space-y-0.5">
      <div className="px-3 pb-1.5 pt-3 text-[10px] font-bold uppercase tracking-wider text-slate-400">{title}</div>
      {items.map((it) => {
        const active = isActive(it.to, path);
        const Icon = it.icon;
        return (
          <a key={it.to} href={`#${it.to}`} onClick={onGo} aria-current={active ? "page" : undefined}
            className={`flex items-center justify-between rounded-lg px-3 py-2 text-[13px] font-semibold transition ${
              active ? "bg-gradient-to-r from-indigo-600 to-indigo-700 text-white shadow-md shadow-indigo-950/40" : "text-slate-300 hover:bg-slate-800/70 hover:text-white"}`}>
            <span className="flex min-w-0 items-center gap-3">
              <Icon className={`h-4 w-4 shrink-0 ${active ? "text-white" : "text-slate-400"}`} />
              <span className="truncate">{it.label}</span>
            </span>
            {!!it.badge && <span className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${active ? "bg-white text-indigo-700" : "bg-red-500 text-white"}`}>{it.badge}</span>}
          </a>
        );
      })}
    </div>
  );
}

export function Shell({ path, children }: { path: string; children: ReactNode }) {
  const { user, isStaff, isAdmin, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [newAlerts, setNewAlerts] = useState(0);
  const [q, setQ] = useState("");

  useEffect(() => {
    if (!isStaff) return;
    let stop = false;
    const tick = () => api<{ id: number }[]>("/alerts?status=New&limit=100").then((a) => !stop && setNewAlerts(a.length)).catch(() => {});
    tick();
    const t = setInterval(tick, 30000);
    return () => { stop = true; clearInterval(t); };
  }, [isStaff, path]);

  const staffItems = STAFF.filter((i) => !i.admin || isAdmin).map((i) => (i.to === "/staff/alerts" ? { ...i, badge: newAlerts } : i));
  const search = (e: React.FormEvent) => {
    e.preventDefault();
    if (!q.trim()) return;
    navigate(isStaff ? `/staff/search?q=${encodeURIComponent(q.trim())}` : `/search?q=${encodeURIComponent(q.trim())}`);
  };

  const sidebar = (
    <aside className="flex h-full w-64 shrink-0 flex-col border-r border-slate-800 bg-[#0B0F19] text-slate-300">
      <div className="flex items-center gap-3 border-b border-slate-800/80 p-5">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-tr from-indigo-700 to-purple-600 text-white shadow-lg shadow-indigo-900/30">
          <Shield className="h-6 w-6 stroke-[2.2]" />
        </div>
        <div className="min-w-0">
          <div className="truncate text-base font-bold leading-tight text-white">{BRAND}</div>
          <div className="truncate text-[11px] font-medium text-slate-400">Scam detection &amp; investigation</div>
        </div>
      </div>
      <nav className="flex-1 space-y-2 overflow-y-auto px-3 py-2" aria-label="Main">
        <NavList title="For citizens" items={PUBLIC} path={path} onGo={() => setOpen(false)} />
        {isStaff && <NavList title="Investigation console" items={staffItems} path={path} onGo={() => setOpen(false)} />}
      </nav>
      <div className="border-t border-slate-800/80 bg-[#090D15] p-4">
        {user ? (
          <div className="flex items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-indigo-600/20 text-sm font-bold text-indigo-300">
                {user.name.slice(0, 1).toUpperCase()}
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-white">{user.name}</p>
                <p className="truncate text-[10px] font-medium capitalize text-indigo-400">{user.role.replace("_", " ")}</p>
              </div>
            </div>
            <button onClick={logout} title="Sign out" aria-label="Sign out" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <a href="#/login" className="flex items-center justify-center gap-2 rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-700">
            <LogIn className="h-4 w-4" /> Staff sign in
          </a>
        )}
      </div>
    </aside>
  );

  return (
    <div className="flex h-screen w-full overflow-hidden">
      <div className="hidden lg:flex">{sidebar}</div>
      {open && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="relative flex">{sidebar}</div>
          <button aria-label="Close menu" className="flex-1 bg-slate-900/50" onClick={() => setOpen(false)} />
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <form onSubmit={search} className="relative max-w-md flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search"
              placeholder={isStaff ? "Search phone, UPI ID, link, company or text…" : "Check a phone number, UPI ID or website…"}
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500" />
          </form>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full bg-red-50 px-3 py-1 text-xs font-semibold text-red-700 sm:flex">Lost money? Call 1930</span>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-4 sm:p-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
