import { useState } from "react";
import { Briefcase, Landmark, ScanSearch, Smartphone, TrendingUp } from "lucide-react";
import { AnalysisResult } from "../../components/Result";
import { Button, Card, ErrorNote, PageHeader } from "../../components/ui";
import { api, type Analysis } from "../../lib/api";
import { useAction } from "../../lib/hooks";

const SAMPLES = [
  { icon: TrendingUp, label: "Investment pitch", text: "VIP Trading Group: earn guaranteed returns of 5% daily, 100% risk free. Only 10 slots left, act now! Pay to profitking@ybl" },
  { icon: Briefcase, label: "Part-time job", text: "Part time job for students! Earn Rs 3000 per day by liking YouTube videos. No interview. Pay registration fee Rs 499 to start." },
  { icon: Landmark, label: "Bank KYC", text: "Dear customer, your KYC has expired and your account will be blocked today. Share the OTP sent to your mobile to update." },
  { icon: Smartphone, label: "Normal message", text: "Reminder: the college library will remain closed on Saturday for stock verification." },
];

export function VerifyPage() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<Analysis | null>(null);
  const { busy, error, run } = useAction();

  const check = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const r = await run(() => api<Analysis>("/analyze", { json: { text } }));
    if (r) setResult(r);
  };

  return (
    <>
      <PageHeader eyebrow="Citizen portal" title="Is this a scam?"
        subtitle="Paste a job offer, investment pitch or payment request. You’ll get a risk score and the reasons — nothing is stored when you check." />
      <Card className="mb-6">
        <form onSubmit={check} className="space-y-4">
          <label className="block">
            <span className="label">Message</span>
            <textarea className="field min-h-36" required maxLength={20000} value={text} onChange={(e) => setText(e.target.value)}
              placeholder="Paste the suspicious message here…" />
          </label>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" busy={busy}><ScanSearch className="h-4 w-4" />Check risk</Button>
            <span className="text-xs text-slate-500">Try a sample:</span>
            {SAMPLES.map((s) => (
              <button key={s.label} type="button" onClick={() => { setText(s.text); setResult(null); }}
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600 hover:border-indigo-300 hover:text-indigo-700">
                <s.icon className="h-3.5 w-3.5" />{s.label}
              </button>
            ))}
          </div>
          <ErrorNote>{error}</ErrorNote>
        </form>
      </Card>
      {result && (
        <>
          <AnalysisResult r={result} />
          <p className="mt-5 text-sm text-slate-600">Seen this scam? <a href="#/report" className="font-semibold text-indigo-600">Report it</a> so investigators and other people are warned.</p>
        </>
      )}
    </>
  );
}
