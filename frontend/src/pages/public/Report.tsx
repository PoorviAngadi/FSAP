import { useRef, useState } from "react";
import { Copy, Send, Upload } from "lucide-react";
import { AnalysisResult } from "../../components/Result";
import { Button, Card, ErrorNote, Field, PageHeader } from "../../components/ui";
import { api, type Analysis } from "../../lib/api";
import { useAction } from "../../lib/hooks";

const PLATFORMS = ["telegram", "instagram", "facebook", "whatsapp", "website", "sms", "call", "other"];
const TYPES = ["investment", "job", "loan", "phishing", "giveaway", "impersonation", "other"];

export function ReportPage() {
  const formRef = useRef<HTMLFormElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [done, setDone] = useState<{ reference_code: string; duplicate_of_earlier_report: boolean; result: Analysis } | null>(null);
  const { busy, error, setError, run } = useAction();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const form = formRef.current!;
    const fd = new FormData(form);
    fd.set("consent", (form.elements.namedItem("consent") as HTMLInputElement).checked ? "true" : "false");
    fd.delete("files");
    if (files.length > 5) return setError("At most 5 screenshots.");
    files.forEach((f) => fd.append("files", f));
    const r = await run(() => api<typeof done>("/reports", { form: fd }));
    if (r) { setDone(r); form.reset(); setFiles([]); window.scrollTo({ top: 0, behavior: "smooth" }); }
  };

  return (
    <>
      <PageHeader eyebrow="Citizen portal" title="Report a scam"
        subtitle="Share what you received: the message, links, phone numbers and screenshots. Remove your own bank details first." />
      {done && (
        <div className="mb-6 space-y-5">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-emerald-700">Report received — thank you.</p>
                <p className="mt-1 text-xs text-slate-500">Save this code to check the status later.</p>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded-lg bg-slate-900 px-4 py-2 font-mono text-lg font-bold tracking-wider text-white">{done.reference_code}</span>
                <Button variant="secondary" size="sm" onClick={() => navigator.clipboard?.writeText(done.reference_code)}><Copy className="h-3.5 w-3.5" />Copy</Button>
              </div>
            </div>
            {done.duplicate_of_earlier_report && <p className="mt-3 text-sm text-slate-600">This matches an earlier report. Repeat reports help investigators link cases.</p>}
          </Card>
          {done.result?.risk_level && <AnalysisResult r={done.result} />}
        </div>
      )}
      <Card>
        <form ref={formRef} onSubmit={submit} className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2">
            <Field label="The message or advertisement">
              <textarea name="message" className="field min-h-32" placeholder="Paste exactly what you received" />
            </Field>
          </div>
          <Field label="Where did you see it?">
            <select name="platform" className="field" defaultValue="">
              <option value="">Choose…</option>{PLATFORMS.map((p) => <option key={p} value={p}>{p[0].toUpperCase() + p.slice(1)}</option>)}
            </select>
          </Field>
          <Field label="Type of scam (if known)">
            <select name="scam_type" className="field" defaultValue="">
              <option value="">Not sure</option>{TYPES.map((p) => <option key={p} value={p}>{p[0].toUpperCase() + p.slice(1)}</option>)}
            </select>
          </Field>
          <Field label="Company or person name"><input name="company_name" className="field" /></Field>
          <Field label="Account, username or channel"><input name="account_handle" className="field" placeholder="@channel or profile link" /></Field>
          <Field label="Phone numbers" hint="Separate with commas"><input name="phones" className="field" /></Field>
          <Field label="Links" hint="Separate with commas"><input name="urls" className="field" /></Field>
          <Field label="When did it happen?"><input name="approx_date" type="date" className="field" /></Field>
          <Field label="Your area"><input name="location" className="field" defaultValue="Belagavi" /></Field>
          <div className="md:col-span-2">
            <Field label="What happened? (optional)"><textarea name="description" className="field min-h-20" /></Field>
          </div>
          <div className="md:col-span-2">
            <span className="label">Screenshots (PNG, JPG or PDF · up to 5 files · 10 MB each)</span>
            <label className="flex cursor-pointer items-center gap-3 rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-sm text-slate-600 hover:border-indigo-400">
              <Upload className="h-5 w-5 text-slate-400" />
              <span>{files.length ? files.map((f) => f.name).join(", ") : "Choose files — text in screenshots is read automatically"}</span>
              <input type="file" name="files" multiple accept="image/png,image/jpeg,image/webp,application/pdf" className="sr-only"
                onChange={(e) => setFiles(Array.from(e.target.files || []))} />
            </label>
          </div>
          <div className="md:col-span-2">
            <Field label="Your email or phone (optional)" hint="Only if investigators may contact you. Never shown publicly.">
              <input name="contact" className="field" />
            </Field>
          </div>
          <label className="flex items-start gap-2.5 text-sm text-slate-700 md:col-span-2">
            <input type="checkbox" name="consent" required className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600" />
            I agree that this report is stored to detect scams and warn others. My contact details are never shown publicly.
          </label>
          <div className="space-y-3 md:col-span-2">
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" busy={busy}><Send className="h-4 w-4" />Submit report</Button>
          </div>
        </form>
      </Card>
    </>
  );
}
