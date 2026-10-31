import { useState } from "react";
import { KeyRound, ShieldCheck } from "lucide-react";
import { Button, Card, ErrorNote, Field, OkNote, PageHeader, Pill } from "../../components/ui";
import { api, type User } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { useAction } from "../../lib/hooks";

export function SecurityPage() {
  const { user, replaceToken } = useAuth();
  const [secret, setSecret] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [enabled, setEnabled] = useState(!!user?.mfa_enabled);
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [ok, setOk] = useState<string | null>(null);
  const mfa = useAction();
  const pass = useAction();

  const setup = async () => { const r = await mfa.run(() => api<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup", { method: "POST" })); if (r) setSecret(r); };
  const enable = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await mfa.run(() => api<User>("/auth/mfa/enable", { json: { code } }))) { setEnabled(true); setSecret(null); setOk("Two-factor authentication is on. You'll need a code at every sign-in."); }
  };
  const change = async (e: React.FormEvent) => {
    e.preventDefault();
    if (pw.new_password !== pw.confirm) { pass.setError("The new passwords don't match."); return; }
    const r = await pass.run(() => api<{ access_token: string }>("/auth/change-password", { json: { current_password: pw.current_password, new_password: pw.new_password } }));
    if (r) { replaceToken(r.access_token); setPw({ current_password: "", new_password: "", confirm: "" }); setOk("Password changed. Other sessions were signed out."); }
  };

  return (
    <>
      <PageHeader eyebrow="Your account" title="Security" subtitle={user ? `${user.name} · ${user.email}` : undefined} />
      <div className="mb-4"><OkNote>{ok}</OkNote></div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title={<span className="inline-flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-indigo-600" />Two-factor authentication</span>}
          actions={enabled ? <Pill tone="green">On</Pill> : <Pill tone="amber">Off</Pill>}>
          {enabled ? <p className="text-sm text-slate-600">Sign-in asks for a 6-digit code from your authenticator app. If you lose your phone, an admin can reset it.</p> : secret ? (
            <form onSubmit={enable} className="space-y-3">
              <p className="text-sm text-slate-600">In Google Authenticator, Microsoft Authenticator or similar, choose “Enter a setup key” and type:</p>
              <p className="select-all rounded-lg bg-slate-900 px-4 py-3 text-center font-mono text-lg tracking-widest text-white">{secret.secret.match(/.{1,4}/g)?.join(" ")}</p>
              <Field label="6-digit code from the app"><input required inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} className="field text-center font-mono text-lg tracking-[0.4em]" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></Field>
              <ErrorNote>{mfa.error}</ErrorNote>
              <Button type="submit" className="w-full" busy={mfa.busy}>Turn on</Button>
            </form>
          ) : (
            <div className="space-y-3">
              <p className="text-sm text-slate-600">Staff accounts must turn this on before using the investigation console.</p>
              <ErrorNote>{mfa.error}</ErrorNote>
              <Button onClick={setup} busy={mfa.busy}>Set up</Button>
            </div>
          )}
        </Card>
        <Card title={<span className="inline-flex items-center gap-2"><KeyRound className="h-4 w-4 text-indigo-600" />Change password</span>}>
          <form onSubmit={change} className="space-y-3">
            <Field label="Current password"><input required type="password" autoComplete="current-password" className="field" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field label="New password" hint="10+ characters with letters and digits."><input required minLength={10} type="password" autoComplete="new-password" className="field" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Field label="Repeat new password"><input required type="password" autoComplete="new-password" className="field" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></Field>
            <ErrorNote>{pass.error}</ErrorNote>
            <Button type="submit" className="w-full" busy={pass.busy}>Change password</Button>
          </form>
        </Card>
      </div>
    </>
  );
}
