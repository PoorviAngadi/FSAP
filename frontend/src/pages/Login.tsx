import { useState } from "react";
import { ArrowRight, Eye, EyeOff, KeyRound, Lock, Mail, Shield } from "lucide-react";
import backdrop from "../assets/login-backdrop.jpg";
import { BRAND } from "../components/Shell";
import { Button, ErrorNote } from "../components/ui";
import { useAuth } from "../lib/auth";
import { navigate } from "../lib/router";

export function LoginPage({ next }: { next?: string }) {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const r = await login(email, password, needOtp ? otp : undefined);
      if (r === "otp") { setNeedOtp(true); setError("Enter the 6-digit code from your authenticator app."); return; }
      navigate(r === "mfa_setup" ? "/staff/security" : next && next !== "/login" ? next : "/staff");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally { setBusy(false); }
  };

  return (
    <div className="relative flex min-h-screen w-full items-center justify-center overflow-hidden bg-slate-950 p-4">
      <img src={backdrop} alt="" className="absolute inset-0 h-full w-full object-cover brightness-[0.42]" />
      <div className="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/60 to-transparent" />
      <div className="relative z-10 flex w-full max-w-md flex-col items-center">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-3 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-tr from-indigo-700 via-indigo-600 to-purple-500 shadow-2xl shadow-indigo-500/40">
            <Shield className="h-9 w-9 stroke-[2.2] text-white" />
          </div>
          <h1 className="text-3xl font-extrabold tracking-tight text-white">{BRAND}</h1>
          <p className="mt-1.5 text-sm font-medium text-indigo-200/90">Scam detection, investigation &amp; awareness for Belagavi District</p>
        </div>
        <form onSubmit={submit} className="w-full rounded-2xl border border-slate-100 bg-white p-8 shadow-2xl shadow-slate-950/70">
          <h2 className="text-2xl font-bold tracking-tight text-slate-900">Staff sign in</h2>
          <p className="mt-1 text-xs text-slate-500">For investigators and administrators. Citizens don’t need an account.</p>
          <div className="mt-6 space-y-4">
            <label className="block">
              <span className="label">Email</span>
              <span className="relative block">
                <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input className="field pl-9" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
              </span>
            </label>
            <label className="block">
              <span className="label">Password</span>
              <span className="relative block">
                <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input className="field pl-9 pr-10" type={show ? "text" : "password"} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
                <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:text-slate-600">
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </span>
            </label>
            {needOtp && (
              <label className="block">
                <span className="label">Authentication code</span>
                <span className="relative block">
                  <KeyRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input className="field pl-9 font-mono tracking-widest" inputMode="numeric" autoComplete="one-time-code" autoFocus
                    placeholder="123456" value={otp} onChange={(e) => setOtp(e.target.value)} />
                </span>
              </label>
            )}
            <ErrorNote>{error}</ErrorNote>
            <Button type="submit" busy={busy} className="w-full py-2.5">Sign in <ArrowRight className="h-4 w-4" /></Button>
          </div>
          <p className="mt-6 text-center text-xs text-slate-500">
            Want to check or report a message? <a href="#/" className="font-semibold text-indigo-600">Go to the citizen portal</a>
          </p>
        </form>
      </div>
    </div>
  );
}
