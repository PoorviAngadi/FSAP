import { useState } from "react";
import { FolderPlus, RefreshCw } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Loading, PageHeader, Pill, RiskBadge } from "../../components/ui";
import { api, type Case, type Item } from "../../lib/api";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";
import { currentPath, navigate } from "../../lib/router";

export function ItemsTable({ items, selectable, selected, onToggle }: { items: Item[]; selectable?: boolean; selected?: Set<number>; onToggle?: (id: number) => void }) {
  if (!items.length) return <Empty title="Nothing here" hint="Try another filter." />;
  return (
    <div className="overflow-x-auto">
      <table className="tbl">
        <thead><tr>{selectable && <th className="w-8" />}<th>Risk</th><th>Message</th><th>From</th><th>Category</th><th>Status</th><th>When</th></tr></thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id} className="row-link" onClick={() => navigate(`/staff/item/${i.id}`)}>
              {selectable && (
                <td onClick={(e) => e.stopPropagation()}>
                  <input type="checkbox" aria-label={`Select item ${i.id}`} checked={selected?.has(i.id)} onChange={() => onToggle?.(i.id)}
                    className="h-4 w-4 rounded border-slate-300 text-indigo-600" />
                </td>
              )}
              <td><RiskBadge level={i.risk_level} score={i.risk_score} /></td>
              <td className="max-w-md"><p className="line-clamp-2 text-slate-700">{i.text || i.ocr_text || "(image only)"}</p></td>
              <td className="whitespace-nowrap"><span className="capitalize">{i.platform || i.origin}</span>{i.author_handle && <div className="text-xs text-slate-500">{i.author_handle}</div>}</td>
              <td>{i.category ? <Pill tone="indigo">{titleCase(i.category)}</Pill> : "—"}</td>
              <td>{i.label ? <Pill tone={i.label === "scam" ? "red" : i.label === "not_scam" ? "green" : "amber"}>{titleCase(i.label)}</Pill> : <span className="text-xs capitalize text-slate-500">{i.review_status}</span>}</td>
              <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(i.posted_at || i.collected_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function QueuePage() {
  const init = currentPath().query;
  const [status, setStatus] = useState(init.get("status") === "all" ? "" : "pending");
  const [level, setLevel] = useState(init.get("level") || "");
  const [origin, setOrigin] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const act = useAction();

  const { data, error, loading, reload } = useLoad(() => {
    const p = new URLSearchParams({ limit: "200" });
    if (status) p.set("review_status", status);
    if (level) p.set("level", level);
    if (origin) p.set("origin", origin);
    if (q) p.set("q", q);
    return api<Item[]>(`/items?${p}`);
  }, [status, level, origin]);

  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const createCase = async () => {
    const title = window.prompt("Case title", "Suspected scam campaign");
    if (!title) return;
    const c = await act.run(() => api<Case>("/cases", { json: { title, item_ids: Array.from(selected) } }));
    if (c) navigate(`/staff/case/${c.id}`);
  };

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Review queue" subtitle="Everything scored 40 or above waits here, highest risk first. Open an item to label it or add it to a case."
        actions={<>
          <Button variant="secondary" size="sm" onClick={reload}><RefreshCw className="h-3.5 w-3.5" />Refresh</Button>
          <Button size="sm" disabled={!selected.size} onClick={createCase} busy={act.busy}><FolderPlus className="h-3.5 w-3.5" />Create case ({selected.size})</Button>
        </>} />
      <Card pad={false}>
        <div className="flex flex-wrap gap-2 border-b border-slate-100 p-4">
          <select className="field w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Review status">
            <option value="pending">Waiting for review</option><option value="">All items</option><option value="reviewed">Reviewed</option>
          </select>
          <select className="field w-auto" value={level} onChange={(e) => setLevel(e.target.value)} aria-label="Risk level">
            <option value="">All levels</option><option value="Critical,High">High + Critical</option>
            <option>Critical</option><option>High</option><option>Medium</option><option>Low</option>
          </select>
          <select className="field w-auto" value={origin} onChange={(e) => setOrigin(e.target.value)} aria-label="Origin">
            <option value="">Reports + monitoring</option><option value="report">Citizen reports</option><option value="monitor">Monitoring</option>
          </select>
          <form onSubmit={(e) => { e.preventDefault(); reload(); }} className="flex flex-1 gap-2">
            <input className="field min-w-48" placeholder="Search text or link" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search text" />
            <Button type="submit" variant="secondary">Filter</Button>
          </form>
        </div>
        <div className="p-4 pb-0"><ErrorNote>{error || act.error}</ErrorNote></div>
        {loading && !data ? <Loading /> : <ItemsTable items={data || []} selectable selected={selected} onToggle={toggle} />}
      </Card>
    </>
  );
}
