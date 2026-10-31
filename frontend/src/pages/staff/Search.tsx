import { useState } from "react";
import { Search } from "lucide-react";
import { Button, Card, Empty, ErrorNote, Loading, PageHeader, Pill } from "../../components/ui";
import { api, type Item } from "../../lib/api";
import { fmtDate, titleCase, useLoad } from "../../lib/hooks";
import { currentPath, navigate } from "../../lib/router";
import { ItemsTable } from "./Queue";

interface Ent { id: number; type: string; value: string; occurrences: number; first_seen: string; last_seen: string }

export function StaffSearchPage() {
  const q = currentPath().query.get("q") || "";
  const [input, setInput] = useState(q);
  const ents = useLoad(() => (q.length >= 2 ? api<Ent[]>(`/entities?q=${encodeURIComponent(q)}`) : Promise.resolve([])), [q]);
  const items = useLoad(() => (q.length >= 2 ? api<Item[]>(`/items?q=${encodeURIComponent(q)}&limit=100`) : Promise.resolve([])), [q]);

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Search" subtitle="Find phone numbers, UPI IDs, links, handles and text across every report and monitored post." />
      <form onSubmit={(e) => { e.preventDefault(); navigate(`/staff/search?q=${encodeURIComponent(input.trim())}`); }} className="mb-6 flex gap-2">
        <input className="field" placeholder="e.g. 9845012345, win@ybl, bit.ly/…" value={input} onChange={(e) => setInput(e.target.value)} aria-label="Search" />
        <Button type="submit"><Search className="h-4 w-4" />Search</Button>
      </form>
      {q && (
        <div className="space-y-6">
          <Card title={`Identifiers matching “${q}”`} pad={false}>
            <div className="p-4 pb-0"><ErrorNote>{ents.error}</ErrorNote></div>
            {ents.loading ? <Loading /> : ents.data && ents.data.length ? (
              <div className="overflow-x-auto"><table className="tbl">
                <thead><tr><th>Type</th><th>Value</th><th className="text-right">Seen in</th><th>First seen</th><th>Last seen</th></tr></thead>
                <tbody>{ents.data.map((e) => (
                  <tr key={e.id}><td><Pill>{titleCase(e.type)}</Pill></td><td className="break-all font-mono text-xs">{e.value}</td>
                    <td className="text-right font-mono">{e.occurrences}</td><td className="text-xs text-slate-500">{fmtDate(e.first_seen)}</td><td className="text-xs text-slate-500">{fmtDate(e.last_seen)}</td></tr>
                ))}</tbody>
              </table></div>
            ) : <Empty title="No identifiers" />}
          </Card>
          <Card title="Items" pad={false}>
            <div className="p-4 pb-0"><ErrorNote>{items.error}</ErrorNote></div>
            {items.loading ? <Loading /> : <ItemsTable items={items.data || []} />}
          </Card>
        </div>
      )}
    </>
  );
}
