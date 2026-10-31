import { useState } from "react";
import { BellRing, Check, CheckCheck } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Loading, PageHeader, Pill, RiskBadge } from "../../components/ui";
import { api, type Alert } from "../../lib/api";
import { fmtDate, useAction, useLoad } from "../../lib/hooks";

export function AlertsPage() {
  const [status, setStatus] = useState("New");
  const { data, error, loading, reload } = useLoad(() => api<Alert[]>(`/alerts${status ? `?status=${status}` : ""}`), [status]);
  const act = useAction();
  const set = async (id: number, s: string) => { if (await act.run(() => api(`/alerts/${id}`, { method: "PATCH", json: { status: s } }))) reload(); };

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Alerts"
        subtitle="Raised when a High or Critical item arrives, a watched phone or UPI ID reappears, or a source fails. Channels follow the alert rules (in-app, email, Telegram, WhatsApp)." />
      <div className="mb-4 flex flex-wrap gap-2">
        {["New", "Acknowledged", "Resolved", ""].map((s) => (
          <button key={s} onClick={() => setStatus(s)}
            className={`rounded-full px-3 py-1.5 text-xs font-semibold ${status === s ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:ring-indigo-300"}`}>{s || "All"}</button>
        ))}
      </div>
      <Card pad={false}>
        <div className="p-4 pb-0"><ErrorNote>{error || act.error}</ErrorNote></div>
        {loading && !data ? <Loading /> : data && data.length ? (
          <ul className="divide-y divide-slate-100">
            {data.map((a) => (
              <li key={a.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center">
                <BellRing className="hidden h-5 w-5 shrink-0 text-indigo-500 sm:block" />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2"><RiskBadge level={a.severity} /><Pill tone={a.status === "New" ? "red" : a.status === "Resolved" ? "green" : "amber"}>{a.status}</Pill>
                    <span className="text-xs text-slate-500">{fmtDate(a.created_at)}</span></div>
                  <p className="mt-1 text-sm text-slate-800">{a.message}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {a.item_id && <a className="mr-3 font-semibold text-indigo-600" href={`#/staff/item/${a.item_id}`}>Item #{a.item_id}</a>}
                    {a.case_id && <a className="mr-3 font-semibold text-indigo-600" href={`#/staff/case/${a.case_id}`}>Case #{a.case_id}</a>}
                    {a.sent_channels.length > 0 && <>Sent via {a.sent_channels.join(", ")}</>}
                  </p>
                </div>
                <div className="flex shrink-0 gap-2">
                  {a.status === "New" && <Button size="sm" variant="secondary" onClick={() => set(a.id, "Acknowledged")}><Check className="h-3.5 w-3.5" />Acknowledge</Button>}
                  {a.status !== "Resolved" && <Button size="sm" variant="secondary" onClick={() => set(a.id, "Resolved")}><CheckCheck className="h-3.5 w-3.5" />Resolve</Button>}
                </div>
              </li>
            ))}
          </ul>
        ) : <Empty title="No alerts" hint="Nothing in this state." />}
      </Card>
    </>
  );
}
