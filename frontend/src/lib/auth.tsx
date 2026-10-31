import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, loadSession, saveSession, setToken, type Session, type User } from "./api";
import { navigate } from "./router";

const STAFF = new Set(["investigator", "ml_admin", "admin", "superadmin"]);
const ADMIN = new Set(["admin", "superadmin"]);

interface AuthCtx {
  user: User | null;
  isStaff: boolean;
  isAdmin: boolean;
  canTrain: boolean;
  login: (email: string, password: string, otp?: string) => Promise<"ok" | "otp" | "mfa_setup">;
  logout: () => void;
  replaceToken: (token: string) => void;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(loadSession);

  const apply = useCallback((s: Session | null) => {
    setSession(s); saveSession(s); setToken(s?.token ?? null);
  }, []);

  const logout = useCallback(() => { apply(null); navigate("/"); }, [apply]);

  useEffect(() => {
    const expired = () => { apply(null); navigate("/login"); };
    const mfa = () => navigate("/staff/security");
    window.addEventListener("auth:expired", expired);
    window.addEventListener("auth:mfa", mfa);
    return () => { window.removeEventListener("auth:expired", expired); window.removeEventListener("auth:mfa", mfa); };
  }, [apply]);

  const login: AuthCtx["login"] = async (email, password, otp) => {
    const form = new URLSearchParams({ username: email.trim(), password });
    if (otp) form.set("otp", otp.replace(/\s/g, ""));
    try {
      const r = await api<{ access_token: string; user: User; mfa_setup_required: boolean }>("/auth/login", { form });
      if (!STAFF.has(r.user.role)) throw new ApiError(403, "This account has no staff access.");
      apply({ token: r.access_token, user: r.user });
      return r.mfa_setup_required ? "mfa_setup" : "ok";
    } catch (e) {
      if (e instanceof ApiError && e.message === "otp_required") return "otp";
      throw e;
    }
  };

  const replaceToken = (t: string) => session && apply({ ...session, token: t });

  const role = session?.user.role ?? "";
  return (
    <Ctx.Provider value={{
      user: session?.user ?? null, isStaff: STAFF.has(role), isAdmin: ADMIN.has(role),
      canTrain: ADMIN.has(role) || role === "ml_admin", login, logout, replaceToken,
    }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
