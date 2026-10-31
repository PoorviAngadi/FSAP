import { useState } from "react";
import { Plus } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Field, Loading, PageHeader, Pill } from "../../components/ui";
import { api, type Watch } from "../../lib/api";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";

const TYPES = ["phone", "upi", "domain", "url", "email", "handle", "company", "keyword"];

export function WatchlistPage() {
  const { data, error, loading, reload, setData } = useLoad(() => api<Watch[]>("/watchlists"));
  const [f, setF] = useState({ type: "phone", value: "", days: "30" });
  const act = useAction();
  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    const ends_at = f.days ? new Date(Date.now() + Number(f.days) * 86400000).toISOString() : null;
    if (await act.run(() => api("/watchlists", { json: { type: f.type, value: f.value, ends_at } }))) { setF({ ...f, value: "" }); reload(); }
  };
  const toggle = async (w: Watch) => {
    if (await act.run(() => api(`/watchlists/${w.id}`, { method: "PATCH", json: { active: !w.active } })))
      setData((d) => d?.map((x) => (x.id === w.id ? { ...x, active: !w.active } : x)) ?? d);
  };

  return (
    <>
      <PageHeader eyebrow="Monitoring" title="Watchlist"
        subtitle="Any new report or monitored post containing a watched identifier is linked to its case and raises an alert." />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Card pad={false} title="Watched identifiers">
            <div className="p-4 pb-0"><ErrorNote>{error || act.error}</ErrorNote></div>
            {loading && !data ? <Loading /> : data && data.length ? (
              <div className="overflow-x-auto"><table className="tbl">
                <thead><tr><th>Type</th><th>Value</th><th>Case</th><th>Until</th><th>Active</th></tr></thead>
                <tbody>{data.map((w) => (
                  <tr key={w.id} className={w.active ? "" : "opacity-60"}>
                    <td><Pill>{titleCase(w.type)}</Pill></td>
                    <td className="break-all font-mono text-xs">{w.value}</td>
                    <td>{w.case_id ? <a className="font-semibold text-indigo-600" href={`#/staff/case/${w.case_id}`}>#{w.case_id}</a> : "—"}</td>
                    <td className="whitespace-nowrap text-xs text-slate-500">{w.ends_at ? fmtDate(w.ends_at) : "No end"}</td>
                    <td><label className="relative inline-flex cursor-pointer items-center">
                      <input type="checkbox" className="peer sr-only" checked={w.active} onChange={() => toggle(w)} aria-label={`Watch ${w.value}`} />
                      <span className="relative h-5 w-9 rounded-full bg-slate-300 transition after:absolute after:left-0.5 after:top-0.5 after:h-4 after:w-4 after:rounded-full after:bg-white after:transition peer-checked:bg-indigo-600 peer-checked:after:translate-x-4" />
                    </label></td>
                  </tr>
                ))}</tbody>
              </table></div>
            ) : <Empty title="Nothing watched" hint="Add an identifier here or press “Watch 30 days” on a case." />}
          </Card>
        </div>
        <Card title="Watch an identifier">
          <form onSubmit={add} className="space-y-3">
            <Field label="Type"><select className="field" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</select></Field>
            <Field label="Value" hint="Stored normalized, e.g. +91 98450 12345 → +919845012345."><input required minLength={2} className="field" value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} /></Field>
            <Field label="Days"><select className="field" value={f.days} onChange={(e) => setF({ ...f, days: e.target.value })}>
              <option value="7">7</option><option value="30">30</option><option value="90">90</option><option value="">No end</option></select></Field>
            <Button type="submit" className="w-full" busy={act.busy}><Plus className="h-4 w-4" />Add</Button>
          </form>
        </Card>
      </div>
    </>
  );
}
