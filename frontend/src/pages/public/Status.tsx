import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { Button, Card, Empty, ErrorNote, PageHeader, Pill, RiskBadge } from "../../components/ui";
import { api, type Level } from "../../lib/api";
import { fmtDate, titleCase, useAction } from "../../lib/hooks";
import { currentPath } from "../../lib/router";

const STEPS = ["Submitted", "Under Review", "Linked to Case", "Verified", "Resolved"];

export function StatusPage() {
  const [code, setCode] = useState("");
  const [r, setR] = useState<{ reference_code: string; status: string; submitted_at: string; risk_level: Level | null; explanation: string[] } | null>(null);
  const { busy, error, run } = useAction();
  const go = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await run(() => api<typeof r>(`/reports/${encodeURIComponent(code.trim())}`));
    if (res) setR(res);
  };
  const step = r ? Math.max(0, STEPS.indexOf(r.status === "Unverified" ? "Verified" : r.status)) : -1;

  return (
    <>
      <PageHeader eyebrow="Citizen portal" title="Track a report" subtitle="Enter the reference code you received after reporting (on the website or from the Telegram bot)." />
      <Card className="mb-6">
        <form onSubmit={go} className="flex flex-wrap gap-2">
          <input className="field max-w-xs font-mono uppercase" placeholder="FSAP-1A2B3C4D" required value={code} onChange={(e) => setCode(e.target.value)} aria-label="Reference code" />
          <Button type="submit" busy={busy}>Check status</Button>
        </form>
        <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>
      </Card>
      {r && (
        <Card title={<span className="font-mono">{r.reference_code}</span>} actions={<RiskBadge level={r.risk_level} />}>
          <ol className="mb-5 grid grid-cols-2 gap-2 sm:grid-cols-5">
            {STEPS.map((s, i) => (
              <li key={s} className={`rounded-lg px-3 py-2 text-xs font-semibold ${i <= step ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-500"}`}>
                {i + 1}. {s === "Verified" && r.status === "Unverified" ? "Unverified" : s}
              </li>
            ))}
          </ol>
          <p className="text-sm text-slate-600">Current status: <b>{r.status}</b> · submitted {fmtDate(r.submitted_at)}</p>
          {r.explanation.length > 0 && <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">{r.explanation.map((x) => <li key={x}>{x}</li>)}</ul>}
        </Card>
      )}
    </>
  );
}

export function PublicSearchPage() {
  const initial = currentPath().query.get("q") || "";
  const [q, setQ] = useState(initial);
  const [res, setRes] = useState<{ matches: { type: string; value: string; suspicious_reports: number }[]; awareness: { id: number; title: string; category: string }[]; note: string } | null>(null);
  const { busy, error, run } = useAction();
  const go = async (query: string) => {
    const r = await run(() => api<typeof res>(`/search?q=${encodeURIComponent(query.trim())}`));
    if (r) setRes(r);
  };
  useEffect(() => { if (initial.length >= 3) go(initial); }, [initial]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <PageHeader eyebrow="Citizen portal" title="Search reports" subtitle="Has a phone number, UPI ID or website been flagged before?" />
      <Card className="mb-6">
        <form onSubmit={(e) => { e.preventDefault(); go(q); }} className="flex flex-wrap gap-2">
          <input className="field max-w-lg" minLength={3} required placeholder="Phone, UPI ID, website or company" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
          <Button type="submit" busy={busy}><Search className="h-4 w-4" />Search</Button>
        </form>
        <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>
      </Card>
      {res && (
        <Card pad={false}>
          {res.matches.length ? (
            <table className="tbl">
              <thead><tr><th>Type</th><th>Value</th><th>Flagged reports</th></tr></thead>
              <tbody>{res.matches.map((m) => (
                <tr key={m.type + m.value}><td><Pill>{titleCase(m.type)}</Pill></td><td className="font-mono">{m.value}</td><td className="font-semibold">{m.suspicious_reports}</td></tr>
              ))}</tbody>
            </table>
          ) : <Empty title="No flagged reports found" hint="That does not prove it is safe. Check official registers before paying anyone." />}
          <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">{res.note}</p>
        </Card>
      )}
    </>
  );
}
