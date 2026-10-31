import { useState } from "react";
import { Pause, Play, Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Field, Loading, OkNote, PageHeader, Pill } from "../../components/ui";
import { api, type Source } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";

function AddSource({ onDone }: { onDone: () => void }) {
  const { data: types } = useLoad(() => api<{ type: string; tier: string }[]>("/sources/types"));
  const [f, setF] = useState({ name: "", type: "", identifier: "", poll_interval_sec: 300, authorization_note: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const act = useAction();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await act.run(() => api<Source & { validation: { ok: boolean; message: string } }>("/sources", { json: { ...f, type: f.type || types?.[0]?.type } }));
    if (r) { setMsg(`${r.name} added. Check: ${r.validation.message}`); setF({ ...f, name: "", identifier: "", authorization_note: "" }); onDone(); }
  };
  return (
    <Card title="Add an authorized source">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Type" hint="Tier A works out of the box. Tier B needs platform approval (Meta API) before it can collect.">
          <select className="field" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>
            {(types || []).map((t) => <option key={t.type} value={t.type}>{titleCase(t.type)} — Tier {t.tier}</option>)}
          </select>
        </Field>
        <Field label="Name"><input required className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Identifier" hint="Channel @username, page ID, RSS/web URL, etc."><input required className="field" value={f.identifier} onChange={(e) => setF({ ...f, identifier: e.target.value })} /></Field>
        <Field label="Poll every (seconds)"><input type="number" min={60} className="field" value={f.poll_interval_sec} onChange={(e) => setF({ ...f, poll_interval_sec: Number(e.target.value) })} /></Field>
        <Field label="Authorization" hint="Why the team may collect this source (public channel, admin consent, MoU…)."><textarea required minLength={3} className="field min-h-16" value={f.authorization_note} onChange={(e) => setF({ ...f, authorization_note: e.target.value })} /></Field>
        <ErrorNote>{act.error}</ErrorNote><OkNote>{msg}</OkNote>
        <Button type="submit" className="w-full" busy={act.busy}><Plus className="h-4 w-4" />Add source</Button>
      </form>
    </Card>
  );
}

export function SourcesPage() {
  const { isAdmin } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api<Source[]>("/sources"));
  const [msg, setMsg] = useState<string | null>(null);
  const act = useAction();
  const validate = async (s: Source) => { const r = await act.run(() => api<{ ok: boolean; message: string }>(`/sources/${s.id}/validate`, { method: "POST" })); if (r) { setMsg(`${s.name}: ${r.message}`); reload(); } };
  const collect = async (s: Source) => { const r = await act.run(() => api<{ new?: number; error?: string }>(`/sources/${s.id}/collect`, { method: "POST" })); if (r) { setMsg(r.error ? `${s.name}: ${r.error}` : `${s.name}: ${r.new ?? 0} new item(s) collected.`); reload(); } };
  const toggle = async (s: Source) => { if (await act.run(() => api(`/sources/${s.id}`, { method: "PATCH", json: { status: s.status === "paused" ? "active" : "paused" } }))) reload(); };

  return (
    <>
      <PageHeader eyebrow="Monitoring" title="Monitored sources"
        subtitle="Only sources the team is authorized to collect. Each is polled on its interval; new posts go through the same detection pipeline as citizen reports." />
      <div className="mb-4 space-y-2"><ErrorNote>{error || act.error}</ErrorNote><OkNote>{msg}</OkNote></div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className={isAdmin ? "min-w-0 xl:col-span-2" : "min-w-0 xl:col-span-3"}>
          <Card pad={false} title="Sources" actions={<Button size="sm" variant="secondary" onClick={reload}><RefreshCw className="h-3.5 w-3.5" />Refresh</Button>}>
            {loading && !data ? <Loading /> : data && data.length ? (
              <div className="overflow-x-auto">
                <table className="tbl">
                  <thead><tr><th>Source</th><th>Status</th><th>Items</th><th>Last fetch</th>{isAdmin && <th />}</tr></thead>
                  <tbody>{data.map((s) => (
                    <tr key={s.id}>
                      <td><p className="font-semibold text-slate-800">{s.name}</p><p className="text-xs text-slate-500">{titleCase(s.type)} · <span className="font-mono">{s.identifier}</span> · every {Math.round(s.poll_interval_sec / 60)} min</p>
                        {s.last_error && <p className="mt-1 text-xs text-red-600">{s.last_error}</p>}</td>
                      <td><Pill tone={s.status === "active" ? "green" : s.status === "failed" ? "red" : "slate"}>{s.status}</Pill></td>
                      <td className="font-mono">{s.items_collected}</td>
                      <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(s.last_fetch_at)}</td>
                      {isAdmin && <td><div className="flex justify-end gap-1">
                        <Button size="sm" variant="ghost" title="Check connection" onClick={() => validate(s)}><ShieldCheck className="h-3.5 w-3.5" /></Button>
                        <Button size="sm" variant="ghost" title="Collect now" disabled={s.status === "paused"} onClick={() => collect(s)}><RefreshCw className="h-3.5 w-3.5" /></Button>
                        <Button size="sm" variant="ghost" title={s.status === "paused" ? "Resume" : "Pause"} onClick={() => toggle(s)}>{s.status === "paused" ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}</Button>
                      </div></td>}
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            ) : <Empty title="No sources yet" hint="Add a public Telegram channel or website to start monitoring." />}
          </Card>
        </div>
        {isAdmin && <AddSource onDone={reload} />}
      </div>
    </>
  );
}
