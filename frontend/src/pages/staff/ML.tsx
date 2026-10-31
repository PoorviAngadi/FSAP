import { useState } from "react";
import { BrainCircuit, Info } from "lucide-react";
import { Button, Card, ErrorNote, Loading, OkNote, PageHeader, Pill, StatCard } from "../../components/ui";
import { api, type MLStatus } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";

const pct = (n?: number) => (n == null ? "—" : `${(n * 100).toFixed(1)}%`);

export function MLPage() {
  const { canTrain } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api<MLStatus>("/ml/status"));
  const [ok, setOk] = useState<string | null>(null);
  const act = useAction();
  if (loading && !data) return <Loading />;
  if (!data) return <ErrorNote>{error}</ErrorNote>;

  const { model, labelled, labelled_total, requirements } = data;
  const classes = ["scam", "not_scam"];
  const ready = labelled_total >= requirements.min_total && classes.every((c) => (labelled[c] || 0) >= requirements.min_per_class);
  const train = async () => {
    const r = await act.run(() => api<{ version: string }>("/ml/train", { json: {} }));
    if (r) { setOk(`Model ${r.version} trained and deployed.`); reload(); }
  };
  const cm = model?.metrics.confusion_matrix;
  const max = cm ? Math.max(1, ...cm.matrix.flat()) : 1;

  return (
    <>
      <PageHeader eyebrow="Detection" title="ML model"
        subtitle="TF-IDF (words + character n-grams) with class-balanced logistic regression, trained only on investigator labels from this system. Numbers below are measured on a held-out 20% split."
        actions={canTrain && <Button onClick={train} busy={act.busy} disabled={!ready}><BrainCircuit className="h-4 w-4" />Train from labels</Button>} />
      <div className="mb-4 space-y-2"><ErrorNote>{act.error}</ErrorNote><OkNote>{ok}</OkNote></div>

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Labelled items" value={labelled_total} icon={<BrainCircuit className="h-5 w-5" />} />
        <StatCard label="Labelled scam" value={labelled.scam || 0} icon={<BrainCircuit className="h-5 w-5" />} tone="red" />
        <StatCard label="Labelled not scam" value={labelled.not_scam || 0} icon={<BrainCircuit className="h-5 w-5" />} tone="emerald" />
        <StatCard label="Model in use" value={model ? model.version : "None"} icon={<BrainCircuit className="h-5 w-5" />} tone="slate" />
      </div>

      {!ready && (
        <div className="mb-6 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <p>Training needs at least {requirements.min_total} labelled items with {requirements.min_per_class}+ in each of “scam” and “not scam”. Label items from the review queue. Until then, scoring uses rules, similarity and identifier reputation only — no ML score is added.</p>
        </div>
      )}

      {model ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card title="Held-out metrics">
            <dl className="grid grid-cols-2 gap-4">
              {[["Accuracy", model.metrics.accuracy], ["Macro F1", model.metrics.macro_f1], ["Macro precision", model.metrics.macro_precision], ["Macro recall", model.metrics.macro_recall]].map(([k, v]) => (
                <div key={k as string}><dt className="text-xs text-slate-500">{k}</dt><dd className="text-2xl font-extrabold text-slate-900">{pct(v as number | undefined)}</dd></div>
              ))}
            </dl>
            <p className="mt-4 text-xs text-slate-500">{model.n_train} train / {model.n_test} test · {model.algorithm} · trained {fmtDate(model.trained_at)}</p>
          </Card>
          <Card title="Per class" pad={false}>
            <table className="tbl"><thead><tr><th>Class</th><th className="text-right">P</th><th className="text-right">R</th><th className="text-right">F1</th><th className="text-right">n</th></tr></thead>
              <tbody>{Object.entries(model.metrics.per_class).map(([k, v]) => (
                <tr key={k}><td>{titleCase(k)}</td><td className="text-right font-mono">{pct(v.precision)}</td><td className="text-right font-mono">{pct(v.recall)}</td><td className="text-right font-mono">{pct(v["f1-score"])}</td><td className="text-right font-mono">{v.support}</td></tr>
              ))}</tbody></table>
          </Card>
          {cm && (
            <Card title="Confusion matrix">
              <div className="overflow-x-auto">
                <table className="text-xs">
                  <thead><tr><th className="p-1 text-left text-slate-500">actual ↓ / predicted →</th>{cm.labels.map((l) => <th key={l} className="p-1 font-semibold">{titleCase(l)}</th>)}</tr></thead>
                  <tbody>{cm.matrix.map((row, i) => (
                    <tr key={i}><th className="p-1 text-left font-semibold">{titleCase(cm.labels[i])}</th>
                      {row.map((n, j) => <td key={j} className="p-1"><div className="flex h-10 min-w-10 items-center justify-center rounded font-mono font-bold"
                        style={{ background: `rgba(79,70,229,${0.08 + 0.8 * (n / max)})`, color: n / max > 0.5 ? "white" : "#1e293b" }}>{n}</div></td>)}
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </Card>
          )}
        </div>
      ) : (
        <Card><p className="text-sm text-slate-600">No model has been trained yet. This page shows real metrics only after training on your own labelled data.</p></Card>
      )}

      {data.history.length > 0 && (
        <Card title="Training history" pad={false} className="mt-6">
          <table className="tbl"><thead><tr><th>Version</th><th>Trained</th><th>Dataset</th><th>Accuracy</th><th>Status</th></tr></thead>
            <tbody>{data.history.map((h) => (
              <tr key={h.version + h.trained_at}><td className="font-mono text-xs">{h.version}</td><td className="text-xs">{fmtDate(h.trained_at)}</td><td className="text-xs">{h.dataset_version}</td>
                <td className="font-mono">{pct(h.metrics.accuracy as number | undefined)}</td><td><Pill tone={h.status === "deployed" ? "green" : "slate"}>{h.status}</Pill></td></tr>
            ))}</tbody></table>
        </Card>
      )}
    </>
  );
}
