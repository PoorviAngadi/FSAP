import { useState } from "react";
import { ArrowLeft, Download, Eye, FileUp, ShieldCheck, ShieldX } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Loading, OkNote, PageHeader, Pill, RiskBadge } from "../../components/ui";
import { api, download, type CaseDetail, type Evidence } from "../../lib/api";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";
import { navigate } from "../../lib/router";
import { PRIORITY_TONE, STATUS_TONE } from "./Cases";
import { ItemsTable } from "./Queue";

const STATUSES = ["Open", "Investigating", "Escalated", "Closed - Confirmed", "Closed - Not Scam"];
const TABS = ["Items", "Evidence", "Timeline", "Identifiers", "Notes"] as const;

export function EvidenceTable({ rows, showCase }: { rows: Evidence[]; showCase?: boolean }) {
  const [checks, setChecks] = useState<Record<number, boolean | undefined>>({});
  const act = useAction();
  const verify = async (id: number) => {
    const r = await act.run(() => api<{ intact: boolean }>(`/evidence/${id}/verify`));
    if (r) setChecks((c) => ({ ...c, [id]: r.intact }));
  };
  if (!rows.length) return <Empty title="No evidence yet" hint="Linking an item to a case snapshots its text and screenshots automatically." />;
  return (
    <div className="overflow-x-auto">
      <div className="px-4 pt-3"><ErrorNote>{act.error}</ErrorNote></div>
      <table className="tbl">
        <thead><tr><th>#</th>{showCase && <th>Case</th>}<th>Type</th><th>Content</th><th>SHA-256</th><th>Captured</th><th>Integrity</th><th /></tr></thead>
        <tbody>{rows.map((e) => (
          <tr key={e.id}>
            <td className="font-mono text-xs">{e.id}</td>
            {showCase && <td><a className="font-mono text-xs font-semibold text-indigo-600" href={`#/staff/case/${e.case_id}`}>{e.case_code}</a></td>}
            <td><Pill>{e.type}</Pill></td>
            <td className="max-w-sm"><p className="line-clamp-2 text-xs text-slate-700">{e.filename || e.content}</p></td>
            <td className="font-mono text-[11px] text-slate-500" title={e.sha256}>{e.sha256.slice(0, 16)}…</td>
            <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(e.captured_at)}</td>
            <td>
              {checks[e.id] === true ? <Pill tone="green"><ShieldCheck className="mr-1 h-3.5 w-3.5" />Intact</Pill>
                : checks[e.id] === false ? <Pill tone="red"><ShieldX className="mr-1 h-3.5 w-3.5" />Tampered</Pill>
                : <Button size="sm" variant="secondary" onClick={() => verify(e.id)}>Verify hash</Button>}
            </td>
            <td>{e.type !== "text" && <Button size="sm" variant="ghost" onClick={() => act.run(() => download(`/evidence/${e.id}/download`, e.filename || `evidence-${e.id}`))}><Download className="h-3.5 w-3.5" /></Button>}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

export function CaseDetailPage({ id }: { id: number }) {
  const { data: c, error, loading, reload } = useLoad(() => api<CaseDetail>(`/cases/${id}`), [id]);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Items");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [evNote, setEvNote] = useState("");
  const [ok, setOk] = useState<string | null>(null);
  const act = useAction();

  if (loading && !c) return <Loading />;
  if (!c) return <ErrorNote>{error}</ErrorNote>;

  const save = async () => {
    const r = await act.run(() => api(`/cases/${id}`, { method: "PATCH", json: { status: status || c.status, priority: priority || c.priority, note: note || null } }));
    if (r) { setNote(""); setOk("Case updated."); reload(); }
  };
  const watch = async () => {
    const r = await act.run(() => api<{ added: number }>(`/cases/${id}/watch-entities?days=30`, { method: "POST" }));
    if (r) { setOk(`${r.added} identifier(s) added to the watchlist for 30 days.`); reload(); }
  };
  const addEvidence = async () => {
    const fd = new FormData();
    if (file) fd.append("file", file);
    fd.append("note", evNote);
    const r = await act.run(() => api(`/cases/${id}/evidence`, { form: fd }));
    if (r) { setFile(null); setEvNote(""); setOk("Evidence added with its SHA-256 recorded."); reload(); setTab("Evidence"); }
  };

  return (
    <>
      <a href="#/staff/cases" className="mb-3 inline-flex items-center gap-1 text-sm font-semibold text-indigo-600"><ArrowLeft className="h-4 w-4" />Investigations</a>
      <PageHeader eyebrow={c.code} title={c.title}
        subtitle={`Opened ${fmtDate(c.created_at)}${c.closed_at ? ` · closed ${fmtDate(c.closed_at)}` : ""}${c.category ? ` · ${titleCase(c.category)}` : ""}`}
        actions={<><Pill tone={STATUS_TONE[c.status]}>{c.status}</Pill><Pill tone={PRIORITY_TONE[c.priority]}>{c.priority} priority</Pill></>} />
      <div className="mb-4 space-y-2"><ErrorNote>{act.error}</ErrorNote><OkNote>{ok}</OkNote></div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Card pad={false}>
            <div className="flex gap-1 overflow-x-auto border-b border-slate-100 px-3 pt-2" role="tablist">
              {TABS.map((t) => {
                const n = { Items: c.items.length, Evidence: c.evidence.length, Timeline: c.timeline.length, Identifiers: c.entities.length, Notes: c.notes.length }[t];
                return (
                  <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                    className={`whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-semibold ${tab === t ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
                    {t} <span className="text-xs text-slate-400">{n}</span>
                  </button>
                );
              })}
            </div>
            {tab === "Items" && <ItemsTable items={c.items} />}
            {tab === "Evidence" && <EvidenceTable rows={c.evidence} />}
            {tab === "Timeline" && (c.timeline.length ? (
              <ol className="relative m-5 border-l-2 border-slate-200">
                {c.timeline.map((t) => (
                  <li key={t.item_id} className="mb-5 ml-5">
                    <span className="absolute -left-[7px] mt-1.5 h-3 w-3 rounded-full bg-indigo-500 ring-4 ring-white" />
                    <p className="text-xs text-slate-500">{fmtDate(t.at)}</p>
                    <p className="text-sm"><a className="font-semibold text-indigo-600" href={`#/staff/item/${t.item_id}`}>Item #{t.item_id}</a> on {t.platform || "report"} <RiskBadge level={t.risk_level} /></p>
                  </li>
                ))}
              </ol>) : <Empty title="Empty" />)}
            {tab === "Identifiers" && (c.entities.length ? (
              <table className="tbl"><tbody>{c.entities.map((e) => (
                <tr key={e.id} className="row-link" onClick={() => navigate(`/staff/search?q=${encodeURIComponent(e.value)}`)}>
                  <td className="w-32"><Pill>{titleCase(e.type)}</Pill></td><td className="break-all font-mono text-xs">{e.value}</td>
                </tr>
              ))}</tbody></table>) : <Empty title="No identifiers" />)}
            {tab === "Notes" && (c.notes.length ? (
              <ul className="divide-y divide-slate-100">{c.notes.map((n, k) => (
                <li key={k} className="px-5 py-3"><p className="text-xs text-slate-500">{fmtDate(n.at)} · user #{n.by}</p><p className="mt-1 text-sm text-slate-800">{n.text}</p></li>
              ))}</ul>) : <Empty title="No notes yet" />)}
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Update case">
            <div className="space-y-3">
              <label className="block"><span className="label">Status</span>
                <select className="field" value={status || c.status} onChange={(e) => setStatus(e.target.value)}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</select>
              </label>
              <label className="block"><span className="label">Priority</span>
                <select className="field" value={priority || c.priority} onChange={(e) => setPriority(e.target.value)}>{["Low", "Medium", "High", "Critical"].map((s) => <option key={s}>{s}</option>)}</select>
              </label>
              <label className="block"><span className="label">Investigation note</span>
                <textarea className="field min-h-20" value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <Button className="w-full" onClick={save} busy={act.busy}>Save</Button>
              {(status || c.status) === "Closed - Confirmed" && c.status !== "Closed - Confirmed" && (
                <p className="text-xs text-slate-500">Confirming gives this case’s phones and UPI IDs full reputation, so future messages using them score High.</p>
              )}
            </div>
          </Card>
          <Card title="Watchlist" actions={<Button size="sm" variant="secondary" onClick={watch}><Eye className="h-3.5 w-3.5" />Watch 30 days</Button>}>
            {c.watchlist.length ? (
              <ul className="space-y-1.5 text-sm">{c.watchlist.map((w) => (
                <li key={w.id} className="flex items-center justify-between gap-2">
                  <span className="truncate"><Pill>{titleCase(w.type)}</Pill> <span className="font-mono text-xs">{w.value}</span></span>
                  <span className="shrink-0 text-[11px] text-slate-500">{w.active ? `until ${fmtDate(w.ends_at)}` : "ended"}</span>
                </li>
              ))}</ul>
            ) : <p className="text-sm text-slate-500">New posts reusing this case’s phone numbers or UPI IDs are linked automatically and raise an alert.</p>}
          </Card>
          <Card title="Add evidence">
            <div className="space-y-3">
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 px-3 py-3 text-xs text-slate-600 hover:border-indigo-400">
                <FileUp className="h-4 w-4 text-slate-400" />{file ? file.name : "Choose a file (screenshot, PDF, export)"}
                <input type="file" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              </label>
              <input className="field" placeholder="Note or URL" value={evNote} onChange={(e) => setEvNote(e.target.value)} />
              <Button className="w-full" variant="secondary" onClick={addEvidence} busy={act.busy} disabled={!file && !evNote.trim()}>Add with SHA-256</Button>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
