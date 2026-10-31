import { useMemo, useState } from "react";
import { FlaskConical, Plus } from "lucide-react";
import { Button, Card, ErrorNote, Field, Loading, PageHeader, Pill } from "../../components/ui";
import { api, type Rule } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { titleCase, useAction, useLoad } from "../../lib/hooks";

const EXAMPLES: Record<string, string> = {
  keyword: '{"terms": ["guaranteed returns", "double your money"]}',
  phrase_list: '{"all": ["registration fee", "job"]}',
  regex: '{"regex": "\\\\b\\\\d{2,3}%\\\\s*(per|a)\\\\s*month"}',
  entity: '{"entity_type": "upi"}',
  numeric: '{"metric": "monthly_return_pct", "op": ">=", "value": 10}',
};

function describe(r: Rule) {
  const p = r.pattern as Record<string, unknown>;
  if (Array.isArray(p.terms)) return (p.terms as string[]).join(", ");
  if (Array.isArray(p.all)) return `all of: ${(p.all as string[]).join(" + ")}`;
  if (p.regex) return String(p.regex);
  if (p.entity_type) return `contains ${p.entity_type}`;
  if (p.metric) return `${p.metric} ${p.op} ${p.value}`;
  return JSON.stringify(p);
}

function TestBox({ rules }: { rules: Rule[] }) {
  const [ruleId, setRuleId] = useState<string>("");
  const [text, setText] = useState("Invest ₹10,000 and get 30% per month guaranteed. Pay to win@ybl");
  const [res, setRes] = useState<{ sample?: { matched: boolean; evidence: string[] }; recent?: { checked: number; matched: number } } | null>(null);
  const act = useAction();
  const run = async () => {
    const r = await act.run(() => api<typeof res>("/rules/test", { json: { rule_id: Number(ruleId || rules[0]?.id), text, recent_items: 200 } }));
    if (r) setRes(r);
  };
  return (
    <Card title={<span className="inline-flex items-center gap-2"><FlaskConical className="h-4 w-4 text-indigo-600" />Test a rule</span>}>
      <div className="space-y-3">
        <select className="field" value={ruleId} onChange={(e) => setRuleId(e.target.value)} aria-label="Rule to test">
          {rules.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <textarea className="field min-h-24" value={text} onChange={(e) => setText(e.target.value)} aria-label="Sample text" />
        <Button className="w-full" variant="secondary" onClick={run} busy={act.busy}>Run</Button>
        <ErrorNote>{act.error}</ErrorNote>
        {res?.sample && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm">
            <p className="font-semibold">{res.sample.matched ? "✔ Matches the sample" : "✘ No match on the sample"}</p>
            {res.sample.evidence.length > 0 && <p className="mt-1 text-xs text-slate-600">Evidence: {res.sample.evidence.join(", ")}</p>}
            {res.recent && <p className="mt-1 text-xs text-slate-600">Would match {res.recent.matched} of the last {res.recent.checked} items.</p>}
          </div>
        )}
      </div>
    </Card>
  );
}

function AddRule({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ name: "", type: "keyword", pattern: EXAMPLES.keyword, category: "investment", weight: 0.4, explanation: "" });
  const act = useAction();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    let pattern: unknown;
    try { pattern = JSON.parse(f.pattern); } catch { act.setError("Pattern must be valid JSON."); return; }
    if (await act.run(() => api("/rules", { json: { ...f, pattern, active: true } }))) { setF({ ...f, name: "", explanation: "" }); onDone(); }
  };
  return (
    <Card title="Add a rule">
      <form onSubmit={submit} className="space-y-3">
        <Field label="Name"><input required className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type"><select className="field" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value, pattern: EXAMPLES[e.target.value] })}>
            {Object.keys(EXAMPLES).map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}</select></Field>
          <Field label="Weight (0–1)"><input type="number" step="0.05" min={0} max={1} className="field" value={f.weight} onChange={(e) => setF({ ...f, weight: Number(e.target.value) })} /></Field>
        </div>
        <Field label="Pattern (JSON)"><textarea className="field min-h-16 font-mono text-xs" value={f.pattern} onChange={(e) => setF({ ...f, pattern: e.target.value })} /></Field>
        <Field label="Category"><input required className="field" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} /></Field>
        <Field label="Explanation shown to citizens"><input className="field" value={f.explanation} onChange={(e) => setF({ ...f, explanation: e.target.value })} /></Field>
        <ErrorNote>{act.error}</ErrorNote>
        <Button type="submit" className="w-full" busy={act.busy}><Plus className="h-4 w-4" />Add rule</Button>
      </form>
    </Card>
  );
}

export function RulesPage() {
  const { canTrain } = useAuth();
  const { data, error, loading, reload, setData } = useLoad(() => api<Rule[]>("/rules"));
  const { data: settings } = useLoad(() => api<Record<string, Record<string, number>>>("/settings"));
  const act = useAction();
  const groups = useMemo(() => {
    const g: Record<string, Rule[]> = {};
    (data || []).forEach((r) => { (g[r.category] ||= []).push(r); });
    return Object.entries(g);
  }, [data]);

  const toggle = async (r: Rule) => {
    const { name, type, pattern, category, weight, scope, explanation } = r;
    const u = await act.run(() => api<Rule>(`/rules/${r.id}`, { method: "PUT", json: { name, type, pattern, category, weight, scope, explanation, active: !r.active } }));
    if (u) setData((d) => d?.map((x) => (x.id === r.id ? u : x)) ?? d);
  };

  return (
    <>
      <PageHeader eyebrow="Detection" title="Detection rules"
        subtitle={`${(data || []).filter((r) => r.active).length} active rules. Each match adds its weight to the rule signal; signals combine as Risk = 100 × (1 − Π(1 − wₖ·sₖ)). Edits are versioned and audited.`} />
      <div className="mb-4"><ErrorNote>{error || act.error}</ErrorNote></div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="min-w-0 space-y-6 xl:col-span-2">
          {loading && !data ? <Loading /> : groups.map(([cat, rules]) => (
            <Card key={cat} title={titleCase(cat)} pad={false}>
              <div className="overflow-x-auto"><table className="tbl">
                <thead><tr><th>Rule</th><th>Pattern</th><th className="text-right">Weight</th><th>v</th><th>Active</th></tr></thead>
                <tbody>{rules.map((r) => (
                  <tr key={r.id} className={r.active ? "" : "opacity-60"}>
                    <td><p className="font-semibold text-slate-800">{r.name}</p><p className="text-xs text-slate-500">{r.explanation}</p></td>
                    <td className="max-w-xs"><Pill>{r.type}</Pill><p className="mt-1 line-clamp-2 break-all font-mono text-[11px] text-slate-600">{describe(r)}</p></td>
                    <td className="text-right font-mono">{r.weight.toFixed(2)}</td>
                    <td className="text-xs text-slate-500">{r.version}</td>
                    <td><label className="relative inline-flex cursor-pointer items-center">
                      <input type="checkbox" className="peer sr-only" checked={r.active} disabled={!canTrain} onChange={() => toggle(r)} aria-label={`Rule ${r.name} active`} />
                      <span className="relative h-5 w-9 rounded-full bg-slate-300 transition after:absolute after:left-0.5 after:top-0.5 after:h-4 after:w-4 after:rounded-full after:bg-white after:transition peer-checked:bg-indigo-600 peer-checked:after:translate-x-4" />
                    </label></td>
                  </tr>
                ))}</tbody>
              </table></div>
            </Card>
          ))}
        </div>
        <div className="space-y-6">
          {data && data.length > 0 && <TestBox rules={data} />}
          {settings && (
            <Card title="Scoring settings">
              {Object.entries(settings).map(([k, v]) => (
                <div key={k} className="mb-3">
                  <p className="text-xs font-bold uppercase tracking-wide text-slate-500">{titleCase(k)}</p>
                  <div className="mt-1 flex flex-wrap gap-1.5">{Object.entries(v).map(([a, b]) => <Pill key={a} tone="indigo">{a}: {String(b)}</Pill>)}</div>
                </div>
              ))}
            </Card>
          )}
          {canTrain && <AddRule onDone={reload} />}
        </div>
      </div>
    </>
  );
}
