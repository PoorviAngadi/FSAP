import { useState } from "react";
import { Briefcase } from "lucide-react";
import { Card, Empty, ErrorNote, Loading, PageHeader, Pill } from "../../components/ui";
import { api, type Case } from "../../lib/api";
import { fmtDate, titleCase, useLoad } from "../../lib/hooks";
import { navigate } from "../../lib/router";

export const STATUS_TONE: Record<string, "slate" | "indigo" | "green" | "amber" | "red"> = {
  Open: "indigo", Investigating: "amber", Escalated: "red", "Closed - Confirmed": "green", "Closed - Not Scam": "slate",
};
export const PRIORITY_TONE: Record<string, "slate" | "indigo" | "green" | "amber" | "red"> = { Low: "slate", Medium: "indigo", High: "amber", Critical: "red" };

export function CasesPage() {
  const [status, setStatus] = useState("");
  const { data, error, loading } = useLoad(() => api<Case[]>(`/cases${status ? `?status=${encodeURIComponent(status)}` : ""}`), [status]);
  const counts = (data || []).reduce<Record<string, number>>((m, c) => ({ ...m, [c.status]: (m[c.status] || 0) + 1 }), {});

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Investigations" subtitle="Cases link reports and posts that share a phone number, UPI ID or link. Create them from the review queue or an item." />
      <div className="mb-4 flex flex-wrap gap-2">
        {["", "Open", "Investigating", "Escalated", "Closed - Confirmed", "Closed - Not Scam"].map((s) => (
          <button key={s} onClick={() => setStatus(s)}
            className={`rounded-full px-3 py-1.5 text-xs font-semibold ${status === s ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:ring-indigo-300"}`}>
            {s || "All"}{!status && s && counts[s] ? ` · ${counts[s]}` : ""}
          </button>
        ))}
      </div>
      <Card pad={false}>
        <div className="p-4 pb-0"><ErrorNote>{error}</ErrorNote></div>
        {loading && !data ? <Loading /> : data && data.length ? (
          <div className="overflow-x-auto">
            <table className="tbl">
              <thead><tr><th>Case</th><th>Title</th><th>Status</th><th>Priority</th><th>Category</th><th>Opened</th></tr></thead>
              <tbody>{data.map((c) => (
                <tr key={c.id} className="row-link" onClick={() => navigate(`/staff/case/${c.id}`)}>
                  <td className="whitespace-nowrap font-mono text-xs font-bold text-slate-900">{c.code}</td>
                  <td className="font-semibold text-slate-800">{c.title}</td>
                  <td><Pill tone={STATUS_TONE[c.status]}>{c.status}</Pill></td>
                  <td><Pill tone={PRIORITY_TONE[c.priority]}>{c.priority}</Pill></td>
                  <td>{titleCase(c.category)}</td>
                  <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(c.created_at)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <Empty title="No cases yet" hint={<span className="inline-flex items-center gap-1"><Briefcase className="h-3.5 w-3.5" />Select items in the review queue and press “Create case”.</span>} />}
      </Card>
    </>
  );
}
