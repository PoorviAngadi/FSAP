import { useState } from "react";
import { ArrowLeft, Check, ExternalLink, FolderPlus, HelpCircle, X } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Loading, PageHeader, Pill, RiskBadge } from "../../components/ui";
import { api, type Case, type ItemDetail } from "../../lib/api";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";
import { navigate } from "../../lib/router";

export function ItemPage({ id }: { id: number }) {
  const { data: i, error, loading, reload } = useLoad(() => api<ItemDetail>(`/items/${id}`), [id]);
  const { data: cases } = useLoad(() => api<Case[]>("/cases"));
  const [caseId, setCaseId] = useState("");
  const act = useAction();

  if (loading && !i) return <Loading />;
  if (!i) return <ErrorNote>{error}</ErrorNote>;

  const label = async (l: string) => { if (await act.run(() => api(`/items/${id}/label`, { json: { label: l } }))) reload(); };
  const addToCase = async () => {
    if (caseId) {
      if (await act.run(() => api(`/cases/${caseId}/items`, { json: { item_ids: [id] } }))) navigate(`/staff/case/${caseId}`);
      return;
    }
    const title = window.prompt("New case title", `${titleCase(i.category || "suspected")} scam`);
    if (!title) return;
    const c = await act.run(() => api<Case>("/cases", { json: { title, item_ids: [id] } }));
    if (c) navigate(`/staff/case/${c.id}`);
  };

  return (
    <>
      <a href="#/staff/queue" className="mb-3 inline-flex items-center gap-1 text-sm font-semibold text-indigo-600"><ArrowLeft className="h-4 w-4" />Review queue</a>
      <PageHeader title={`Item #${i.id}`} subtitle={`${titleCase(i.origin)} · ${i.platform || "—"} · collected ${fmtDate(i.collected_at)}`}
        actions={<><RiskBadge level={i.risk_level} score={i.risk_score} />{i.category && <Pill tone="indigo">{titleCase(i.category)}</Pill>}</>} />
      <div className="mb-4 space-y-2">
        {i.duplicate_of_id && <Pill tone="amber">Exact duplicate of <a className="ml-1 underline" href={`#/staff/item/${i.duplicate_of_id}`}>item #{i.duplicate_of_id}</a></Pill>}
        {i.suggested_case_id && <div><Pill tone="indigo">Shares identifiers with <a className="ml-1 underline" href={`#/staff/case/${i.suggested_case_id}`}>case #{i.suggested_case_id}</a></Pill></div>}
        <ErrorNote>{act.error}</ErrorNote>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <Card title="Content">
            <pre className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-800">{i.text || "(no text)"}</pre>
            {i.ocr_text && (<><p className="mb-2 mt-4 text-xs font-bold uppercase tracking-wide text-slate-500">Text read from images (OCR)</p>
              <pre className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-800">{i.ocr_text}</pre></>)}
            <div className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-xs text-slate-500">
              {i.author_handle && <span>Author: <b className="text-slate-700">{i.author_handle}</b></span>}
              <span>Posted: {fmtDate(i.posted_at)}</span>
              {i.url && <a href={i.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-indigo-600">Open original<ExternalLink className="h-3 w-3" /></a>}
            </div>
          </Card>
          <Card title="Signals" pad={false}>
            {i.detections.length ? (
              <table className="tbl"><thead><tr><th>Signal</th><th>Detail</th><th>Evidence</th><th className="text-right">Score</th></tr></thead>
                <tbody>{i.detections.map((d, k) => (
                  <tr key={k}><td><Pill>{d.signal}</Pill></td><td>{String(d.details.name ?? d.details.label ?? d.model_version ?? "")}</td>
                    <td className="text-xs text-slate-600">{Array.isArray(d.details.evidence) ? (d.details.evidence as string[]).join(", ") : ""}</td>
                    <td className="text-right font-mono">{d.score.toFixed(2)}</td></tr>
                ))}</tbody></table>
            ) : <Empty title="No signals" />}
          </Card>
          {i.media.length > 0 && (
            <Card title="Attachments" pad={false}>
              <table className="tbl"><tbody>{i.media.map((m) => (
                <tr key={m.id}><td>{m.filename}</td><td className="font-mono text-xs text-slate-500">{m.sha256.slice(0, 24)}…</td></tr>
              ))}</tbody></table>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card title="Why it was flagged">
            {i.explanation.length ? <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-700">{i.explanation.map((x) => <li key={x}>{x}</li>)}</ul>
              : <p className="text-sm text-slate-500">No indicators.</p>}
          </Card>
          <Card title="Decision">
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant={i.label === "scam" ? "primary" : "secondary"} onClick={() => label("scam")}><Check className="h-3.5 w-3.5" />Scam</Button>
              <Button size="sm" variant={i.label === "not_scam" ? "primary" : "secondary"} onClick={() => label("not_scam")}><X className="h-3.5 w-3.5" />Not scam</Button>
              <Button size="sm" variant={i.label === "unsure" ? "primary" : "secondary"} onClick={() => label("unsure")}><HelpCircle className="h-3.5 w-3.5" />Unsure</Button>
            </div>
            <p className="mt-2 text-xs text-slate-500">Labels become training data for the ML model.</p>
            <div className="mt-4 space-y-2">
              <select className="field" value={caseId} onChange={(e) => setCaseId(e.target.value)} aria-label="Add to case">
                <option value="">New case…</option>
                {(cases || []).filter((c) => !c.status.startsWith("Closed")).map((c) => <option key={c.id} value={c.id}>{c.code} — {c.title}</option>)}
              </select>
              <Button className="w-full" onClick={addToCase} busy={act.busy}><FolderPlus className="h-4 w-4" />{caseId ? "Add to case" : "Create case"}</Button>
            </div>
            {i.case_ids.length > 0 && <p className="mt-3 text-xs text-slate-500">In case: {i.case_ids.map((c) => <a key={c} className="mr-2 font-semibold text-indigo-600" href={`#/staff/case/${c}`}>#{c}</a>)}</p>}
          </Card>
          <Card title="Identifiers" pad={false}>
            {i.entities.length ? (
              <table className="tbl"><tbody>{i.entities.map((e) => (
                <tr key={e.id} className="row-link" onClick={() => navigate(`/staff/search?q=${encodeURIComponent(e.value)}`)}>
                  <td><Pill>{titleCase(e.type)}</Pill></td><td className="break-all font-mono text-xs">{e.value}</td><td className="text-right text-xs text-slate-500">{e.occurrences}×</td>
                </tr>
              ))}</tbody></table>
            ) : <Empty title="None found" />}
          </Card>
          {i.similar.length > 0 && (
            <Card title="Similar items">
              <div className="flex flex-wrap gap-2">{i.similar.map((s) => (
                <a key={s.item_id} href={`#/staff/item/${s.item_id}`} className="rounded-md bg-indigo-50 px-2 py-1 text-xs font-semibold text-indigo-700">#{s.item_id} · {Math.round(s.score * 100)}%</a>
              ))}</div>
            </Card>
          )}
          {i.engagement.length > 0 && (
            <Card title="Engagement">
              <ul className="space-y-1 text-xs text-slate-600">{i.engagement.map((e, k) => (
                <li key={k}>{fmtDate(String(e.captured_at))}: {["views", "likes", "comments", "replies", "forwards"].filter((x) => e[x] != null).map((x) => `${e[x]} ${x}`).join(", ")}</li>
              ))}</ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
