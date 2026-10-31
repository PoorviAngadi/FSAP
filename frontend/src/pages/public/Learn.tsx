import { useState } from "react";
import { AlertTriangle, BadgeCheck, ExternalLink, MapPin, ShieldCheck } from "lucide-react";
import { Card, Empty, ErrorNote, Loading, PageHeader, Pill } from "../../components/ui";
import { api } from "../../lib/api";
import { fmtDate, titleCase, useLoad } from "../../lib/hooks";

interface Article { id: number; category: string; title: string; body: string; warning_signs: string[]; safety_tips: string[] }
interface LocalAlert { id: number; category: string; location: string; title: string; description: string; verified: boolean; published_at: string }
interface Resource { id: number; organization: string; category: string; description: string; link: string }

export function AwarenessPage() {
  const { data, error, loading } = useLoad(() => api<Article[]>("/awareness"));
  const [cat, setCat] = useState("all");
  const cats = Array.from(new Set((data || []).map((a) => a.category)));
  const list = (data || []).filter((a) => cat === "all" || a.category === cat);
  return (
    <>
      <PageHeader eyebrow="Awareness" title="Common scams and how to spot them" subtitle="Warning signs and safety steps for the scams most reported in and around Belagavi." />
      <div className="mb-5 flex flex-wrap gap-2">
        {["all", ...cats].map((c) => (
          <button key={c} onClick={() => setCat(c)}
            className={`rounded-full px-3 py-1.5 text-xs font-semibold ${cat === c ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:ring-indigo-300"}`}>
            {c === "all" ? "All" : titleCase(c)}
          </button>
        ))}
      </div>
      {loading ? <Loading /> : <ErrorNote>{error}</ErrorNote>}
      <div className="grid gap-5 lg:grid-cols-2">
        {list.map((a) => (
          <Card key={a.id}>
            <Pill tone="indigo">{titleCase(a.category)}</Pill>
            <h3 className="mt-3 text-lg font-bold text-slate-900">{a.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{a.body}</p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div>
                <p className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-orange-700"><AlertTriangle className="h-3.5 w-3.5" />Warning signs</p>
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{a.warning_signs.map((x) => <li key={x}>{x}</li>)}</ul>
              </div>
              <div>
                <p className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-emerald-700"><ShieldCheck className="h-3.5 w-3.5" />Stay safe</p>
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">{a.safety_tips.map((x) => <li key={x}>{x}</li>)}</ul>
              </div>
            </div>
          </Card>
        ))}
      </div>
    </>
  );
}

export function BelagaviAlertsPage() {
  const { data, error, loading } = useLoad(() => api<LocalAlert[]>("/local-alerts"));
  return (
    <>
      <PageHeader eyebrow="Hyper-local" title="Belagavi scam alerts" subtitle="Current warnings for Belagavi District. Verified alerts are confirmed by an authority; others are reported patterns." />
      {loading ? <Loading /> : <ErrorNote>{error}</ErrorNote>}
      {data && !data.length && <Card><Empty title="No alerts published yet" hint="Administrators publish alerts from the Citizen Reports page." /></Card>}
      <div className="space-y-4">
        {(data || []).map((a) => (
          <Card key={a.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">{a.title}</h3>
                <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-500"><MapPin className="h-3.5 w-3.5" />{a.location} · {titleCase(a.category)} · {fmtDate(a.published_at)}</p>
              </div>
              {a.verified ? <Pill tone="green"><BadgeCheck className="mr-1 h-3.5 w-3.5" />Verified</Pill> : <Pill tone="amber">Reported, not verified</Pill>}
            </div>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">{a.description}</p>
          </Card>
        ))}
      </div>
    </>
  );
}

export function ResourcesPage() {
  const { data, error, loading } = useLoad(() => api<Resource[]>("/resources"));
  return (
    <>
      <PageHeader eyebrow="Verify & report" title="Trusted resources" subtitle="Official places to verify an adviser or company, and to report fraud." />
      {loading ? <Loading /> : <ErrorNote>{error}</ErrorNote>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(data || []).map((r) => (
          <a key={r.id} href={r.link} target="_blank" rel="noopener noreferrer"
            className="group rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300 hover:shadow-md">
            <Pill tone="indigo">{r.category}</Pill>
            <h3 className="mt-3 flex items-center gap-1.5 font-bold text-slate-900 group-hover:text-indigo-700">{r.organization}<ExternalLink className="h-3.5 w-3.5" /></h3>
            <p className="mt-1.5 text-sm text-slate-600">{r.description}</p>
            <p className="mt-3 truncate font-mono text-xs text-slate-400">{r.link.replace(/^https?:\/\//, "")}</p>
          </a>
        ))}
      </div>
    </>
  );
}
