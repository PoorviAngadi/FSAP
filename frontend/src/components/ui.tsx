import type { ButtonHTMLAttributes, ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Inbox, Loader2 } from "lucide-react";
import type { Level } from "../lib/api";

export const LEVEL_STYLE: Record<Level, string> = {
  Low: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  Medium: "bg-amber-50 text-amber-800 ring-amber-600/25",
  High: "bg-orange-50 text-orange-700 ring-orange-600/25",
  Critical: "bg-red-50 text-red-700 ring-red-600/25",
};
export const LEVEL_COLOR: Record<Level, string> = { Low: "#10B981", Medium: "#F59E0B", High: "#F97316", Critical: "#DC2626" };
export const LEVELS: Level[] = ["Low", "Medium", "High", "Critical"];

export function RiskBadge({ level, score }: { level?: Level | null; score?: number }) {
  if (!level) return <span className="text-slate-400">—</span>;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ring-1 ring-inset ${LEVEL_STYLE[level]}`}>
      {level}{score !== undefined && <span className="font-mono font-semibold opacity-80">{Math.round(score)}</span>}
    </span>
  );
}

export function Pill({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "indigo" | "green" | "amber" | "red" }) {
  const t = {
    slate: "bg-slate-100 text-slate-700", indigo: "bg-indigo-50 text-indigo-700",
    green: "bg-emerald-50 text-emerald-700", amber: "bg-amber-50 text-amber-800", red: "bg-red-50 text-red-700",
  }[tone];
  return <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-semibold ${t}`}>{children}</span>;
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; size?: "sm" | "md"; busy?: boolean };
export function Button({ variant = "primary", size = "md", busy, className = "", children, disabled, ...rest }: BtnProps) {
  const v = {
    primary: "bg-indigo-600 text-white hover:bg-indigo-700 shadow-sm shadow-indigo-900/10",
    secondary: "bg-white text-slate-700 ring-1 ring-inset ring-slate-300 hover:bg-slate-50",
    ghost: "text-indigo-700 hover:bg-indigo-50",
    danger: "bg-white text-red-700 ring-1 ring-inset ring-red-300 hover:bg-red-50",
  }[variant];
  const s = size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-4 py-2 text-sm";
  return (
    <button {...rest} disabled={disabled || busy}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-semibold transition disabled:opacity-60 disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 ${v} ${s} ${className}`}>
      {busy && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  );
}

export function Card({ title, actions, children, className = "", pad = true }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <h3 className="text-sm font-bold text-slate-900">{title}</h3>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={pad ? "p-5" : ""}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, subtitle, actions, eyebrow }: { title: string; subtitle?: ReactNode; actions?: ReactNode; eyebrow?: string }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <p className="mb-1 text-[11px] font-bold uppercase tracking-wider text-indigo-600">{eyebrow}</p>}
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({ label, value, icon, tone = "indigo", onClick }: { label: string; value: ReactNode; icon: ReactNode; tone?: "indigo" | "orange" | "red" | "emerald" | "slate"; onClick?: () => void }) {
  const t = { indigo: "bg-indigo-50 text-indigo-600", orange: "bg-orange-50 text-orange-600", red: "bg-red-50 text-red-600", emerald: "bg-emerald-50 text-emerald-600", slate: "bg-slate-100 text-slate-600" }[tone];
  return (
    <button onClick={onClick} disabled={!onClick}
      className="flex w-full items-center gap-4 rounded-xl border border-slate-200 bg-white p-5 text-left shadow-sm transition enabled:hover:border-indigo-300 enabled:hover:shadow-md">
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${t}`}>{icon}</span>
      <span className="min-w-0">
        <span className="block text-2xl font-extrabold tabular-nums text-slate-900">{value}</span>
        <span className="block text-xs font-medium text-slate-500">{label}</span>
      </span>
    </button>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex items-start gap-2 rounded-lg bg-red-50 px-3.5 py-2.5 text-sm text-red-800 ring-1 ring-inset ring-red-200">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /><span>{children}</span>
    </div>
  );
}

export function OkNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <div role="status" className="flex items-start gap-2 rounded-lg bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-800 ring-1 ring-inset ring-emerald-200">
      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /><span>{children}</span>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <div className="flex items-center gap-2 py-10 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{label}</div>;
}

export function Empty({ title, hint }: { title: string; hint?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-12 text-center">
      <Inbox className="h-8 w-8 text-slate-300" />
      <p className="text-sm font-semibold text-slate-600">{title}</p>
      {hint && <p className="max-w-md text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

/** Gauge 0–100 drawn as an SVG arc. */
export function RiskGauge({ score, level }: { score: number; level: Level }) {
  const r = 70, c = Math.PI * r, pct = Math.max(0, Math.min(100, score)) / 100;
  return (
    <div className="relative mx-auto h-[110px] w-[180px]">
      <svg viewBox="0 0 180 100" className="h-full w-full" role="img" aria-label={`Risk ${Math.round(score)} of 100, ${level}`}>
        <path d="M20 90 A70 70 0 0 1 160 90" fill="none" stroke="#E2E8F0" strokeWidth="16" strokeLinecap="round" />
        <path d="M20 90 A70 70 0 0 1 160 90" fill="none" stroke={LEVEL_COLOR[level]} strokeWidth="16" strokeLinecap="round"
          strokeDasharray={`${c * pct} ${c}`} />
      </svg>
      <div className="absolute inset-x-0 bottom-0 text-center">
        <div className="text-4xl font-extrabold tabular-nums text-slate-900">{Math.round(score)}</div>
        <div className="text-[11px] font-medium text-slate-500">out of 100</div>
      </div>
    </div>
  );
}
