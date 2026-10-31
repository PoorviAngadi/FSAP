import { Info, ShieldAlert } from "lucide-react";
import type { Analysis } from "../lib/api";
import { titleCase } from "../lib/hooks";
import { Card, LEVEL_STYLE, RiskBadge, RiskGauge } from "./ui";

/** Risk result card shared by Verify, Report and the rules sandbox. */
export function AnalysisResult({ r }: { r: Analysis }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[300px_1fr]" aria-live="polite">
      <Card>
        <div className="flex flex-col items-center gap-3 text-center">
          <RiskGauge score={r.risk_score} level={r.risk_level} />
          <span className={`rounded-full px-3 py-1 text-sm font-bold ring-1 ring-inset ${LEVEL_STYLE[r.risk_level]}`}>{r.risk_level} risk</span>
          {r.category && <p className="text-xs text-slate-500">Looks like: <b className="text-slate-700">{titleCase(r.category)} scam</b></p>}
          {r.ml && <p className="text-[11px] text-slate-500">ML model {r.ml.model_version}: {(r.ml.scam_probability * 100).toFixed(0)}% scam</p>}
        </div>
      </Card>
      <div className="space-y-5">
        {r.insufficient_information && (
          <div className="flex gap-2 rounded-lg bg-slate-100 px-4 py-3 text-sm text-slate-700">
            <Info className="mt-0.5 h-4 w-4 shrink-0" />Not enough information for a meaningful check. Paste the full message, link or phone number.
          </div>
        )}
        <Card title="Why">
          {r.indicators.length || r.explanation.length ? (
            <ul className="space-y-2">
              {r.explanation.map((x) => (
                <li key={x} className="flex gap-2 text-sm text-slate-700"><ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-orange-500" />{x}</li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-500">No known scam indicators found.</p>}
          {r.indicators.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {r.indicators.map((i) => (
                <span key={i.name} className="rounded-md bg-slate-100 px-2 py-1 text-[11px] text-slate-600">
                  {i.name} · <span className="font-mono">{i.weight.toFixed(2)}</span>
                </span>
              ))}
            </div>
          )}
        </Card>
        <Card title="What to do">
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-700">{r.safety_actions.map((x) => <li key={x}>{x}</li>)}</ul>
          {r.entities.length > 0 && (
            <p className="mt-4 text-xs text-slate-500">Found: {r.entities.map((e) => `${e.type} ${e.value}`).join(" · ")}</p>
          )}
          <p className="mt-3 text-xs text-slate-400">{r.disclaimer}</p>
        </Card>
      </div>
    </div>
  );
}

export { RiskBadge };
