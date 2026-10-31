import { useState } from "react";
import { Megaphone } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Field, Loading, OkNote, PageHeader, RiskBadge } from "../../components/ui";
import { api, type ReportRow } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";

const STATUSES = ["Submitted", "Under Review", "Linked to Case", "Verified", "Unverified", "Resolved"];
const CATS = ["investment", "job", "loan", "upi", "kyc", "lottery", "impersonation", "other"];

function PublishAlert() {
  const [f, setF] = useState({ category: "investment", title: "", description: "", location: "Belagavi", verified: true });
  const [ok, setOk] = useState<string | null>(null);
  const act = useAction();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await act.run(() => api("/local-alerts", { json: f }))) { setOk("Published on the public Belagavi alerts page."); setF({ ...f, title: "", description: "" }); }
  };
  return (
    <Card title={<span className="inline-flex items-center gap-2"><Megaphone className="h-4 w-4 text-indigo-600" />Publish a Belagavi alert</span>}>
      <form onSubmit={submit} className="space-y-3">
        <Field label="Category"><select className="field" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{titleCase(c)}</option>)}</select></Field>
        <Field label="Title"><input required className="field" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="What citizens should know"><textarea required className="field min-h-24" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <Field label="Area"><input className="field" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} /></Field>
        <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={f.verified} onChange={(e) => setF({ ...f, verified: e.target.checked })} className="h-4 w-4 rounded border-slate-300" />Verified by the team</label>
        <ErrorNote>{act.error}</ErrorNote><OkNote>{ok}</OkNote>
        <Button type="submit" className="w-full" busy={act.busy}>Publish</Button>
      </form>
    </Card>
  );
}

export function ReportsPage() {
  const { isAdmin } = useAuth();
  const [status, setStatus] = useState("");
  const { data, error, loading, setData } = useLoad(() => api<ReportRow[]>(`/reports${status ? `?status=${encodeURIComponent(status)}` : ""}`), [status]);
  const act = useAction();
  const change = async (r: ReportRow, s: string) => {
    if (await act.run(() => api(`/reports/${r.id}`, { method: "PATCH", json: { status: s } })))
      setData((d) => d?.map((x) => (x.id === r.id ? { ...x, status: s } : x)) ?? d);
  };

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Citizen reports"
        subtitle="Each report is scored on arrival. The status here is what the reporter sees when they check their reference code." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className={isAdmin ? "min-w-0 xl:col-span-2" : "min-w-0 xl:col-span-3"}>
          <Card pad={false} actions={
            <select className="field w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status">
              <option value="">All statuses</option>{STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>} title="Reports">
            <div className="p-4 pb-0"><ErrorNote>{error || act.error}</ErrorNote></div>
            {loading && !data ? <Loading /> : data && data.length ? (
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>Reference</th><th>Risk</th><th>Report</th><th>Where</th><th>Submitted</th><th>Status</th></tr></thead>
                  <tbody>{data.map((r) => (
                    <tr key={r.id}>
                      <td className="whitespace-nowrap font-mono text-xs font-bold">
                        {r.item_id ? <a className="text-indigo-600" href={`#/staff/item/${r.item_id}`}>{r.reference_code}</a> : r.reference_code}
                      </td>
                      <td><RiskBadge level={r.risk_level} /></td>
                      <td className="max-w-sm">
                        <p className="line-clamp-2 text-slate-700">{r.description}</p>
                        <p className="text-xs text-slate-500">{[r.platform, titleCase(r.scam_type), r.company_name, r.account_handle].filter((x) => x && x !== "—").join(" · ")}</p>
                      </td>
                      <td className="text-xs">{r.location || "—"}</td>
                      <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(r.submitted_at)}</td>
                      <td><select className="field w-auto py-1 text-xs" value={r.status} onChange={(e) => change(r, e.target.value)} aria-label={`Status of ${r.reference_code}`}>
                        {STATUSES.map((s) => <option key={s}>{s}</option>)}</select></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <Empty title="No reports" hint="Citizen reports from the portal and the bots appear here." />}
          </Card>
        </div>
        {isAdmin && <PublishAlert />}
      </div>
    </>
  );
}
