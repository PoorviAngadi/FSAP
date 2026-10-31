import { Fragment, useState } from "react";
import { UserPlus } from "lucide-react";
import { Button, Card, ErrorNote, Field, Loading, PageHeader, Pill } from "../../components/ui";
import { api, type User } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { fmtDate, titleCase, useAction, useLoad } from "../../lib/hooks";

const ROLES = ["reporter", "investigator", "ml_admin", "admin", "superadmin"];

export function UsersPage() {
  const { user: me } = useAuth();
  const { data, error, loading, reload, setData } = useLoad(() => api<User[]>("/auth/users"));
  const [f, setF] = useState({ name: "", email: "", password: "", role: "investigator" });
  const act = useAction();
  const patch = async (u: User, body: Record<string, unknown>) => {
    const r = await act.run(() => api<User>(`/auth/users/${u.id}`, { method: "PATCH", json: body }));
    if (r) setData((d) => d?.map((x) => (x.id === u.id ? r : x)) ?? d);
  };
  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await act.run(() => api("/auth/users", { json: f }))) { setF({ name: "", email: "", password: "", role: "investigator" }); reload(); }
  };

  return (
    <>
      <PageHeader eyebrow="Administration" title="Users & roles" subtitle="Staff need two-factor authentication before they can use the console. Every change here is in the audit log." />
      <div className="mb-4"><ErrorNote>{error || act.error}</ErrorNote></div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="min-w-0 xl:col-span-2">
          <Card pad={false} title="Accounts">
            {loading && !data ? <Loading /> : (
              <div className="overflow-x-auto"><table className="tbl">
                <thead><tr><th>User</th><th>Role</th><th>2FA</th><th>Last login</th><th /></tr></thead>
                <tbody>{(data || []).map((u) => (
                  <tr key={u.id} className={u.active ? "" : "opacity-60"}>
                    <td><p className="font-semibold text-slate-800">{u.name}</p><p className="text-xs text-slate-500">{u.email}</p>
                      {u.locked && <Pill tone="red">Locked</Pill>}{!u.active && <Pill>Disabled</Pill>}</td>
                    <td><select className="field w-auto py-1 text-xs" value={u.role} disabled={u.id === me?.id} onChange={(e) => patch(u, { role: e.target.value })} aria-label={`Role of ${u.email}`}>
                      {ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select></td>
                    <td>{u.mfa_enabled ? <Pill tone="green">On</Pill> : <Pill tone="amber">Off</Pill>}</td>
                    <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(u.last_login_at)}</td>
                    <td><div className="flex justify-end gap-1">
                      {u.locked && <Button size="sm" variant="ghost" onClick={() => patch(u, { unlock: true })}>Unlock</Button>}
                      {u.mfa_enabled && u.id !== me?.id && <Button size="sm" variant="ghost" onClick={() => window.confirm(`Reset 2FA for ${u.email}?`) && patch(u, { reset_mfa: true })}>Reset 2FA</Button>}
                      {u.id !== me?.id && <Button size="sm" variant="ghost" onClick={() => patch(u, { active: !u.active })}>{u.active ? "Disable" : "Enable"}</Button>}
                    </div></td>
                  </tr>
                ))}</tbody>
              </table></div>
            )}
          </Card>
        </div>
        <Card title="Add a staff account">
          <form onSubmit={create} className="space-y-3">
            <Field label="Name"><input required className="field" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
            <Field label="Email"><input required type="email" className="field" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
            <Field label="Temporary password" hint="10+ characters, letters and digits, not containing the email name."><input required minLength={10} type="password" autoComplete="new-password" className="field" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
            <Field label="Role"><select className="field" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{ROLES.map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select></Field>
            <Button type="submit" className="w-full" busy={act.busy}><UserPlus className="h-4 w-4" />Create</Button>
          </form>
        </Card>
      </div>
    </>
  );
}

interface AuditRow { id: number; user_id: number | null; action: string; object_type: string; object_id: string; before: unknown; after: unknown; ip: string | null; at: string }

export function AuditPage() {
  const [type, setType] = useState("");
  const { data, error, loading } = useLoad(() => api<AuditRow[]>(`/audit?limit=500${type ? `&object_type=${type}` : ""}`), [type]);
  const [open, setOpen] = useState<number | null>(null);
  return (
    <>
      <PageHeader eyebrow="Administration" title="Audit log" subtitle="Append-only record of every change: who, what, before and after, from which IP." />
      <Card pad={false} actions={
        <select className="field w-auto" value={type} onChange={(e) => setType(e.target.value)} aria-label="Object type">
          <option value="">Everything</option>{["case", "item", "evidence", "rule", "source", "user", "report", "alert", "watchlist", "setting", "ml_model"].map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
        </select>} title="Events">
        <div className="p-4 pb-0"><ErrorNote>{error}</ErrorNote></div>
        {loading && !data ? <Loading /> : (
          <div className="overflow-x-auto"><table className="tbl">
            <thead><tr><th>When</th><th>User</th><th>Action</th><th>Object</th><th>IP</th></tr></thead>
            <tbody>{(data || []).map((a) => (
              <Fragment key={a.id}>
                <tr className="row-link" onClick={() => setOpen(open === a.id ? null : a.id)}>
                  <td className="whitespace-nowrap text-xs text-slate-500">{fmtDate(a.at)}</td>
                  <td className="text-xs">{a.user_id ? `#${a.user_id}` : "system"}</td>
                  <td><Pill tone="indigo">{titleCase(a.action)}</Pill></td>
                  <td className="text-xs">{a.object_type} #{a.object_id}</td>
                  <td className="font-mono text-xs text-slate-500">{a.ip || "—"}</td>
                </tr>
                {open === a.id && (
                  <tr><td colSpan={5} className="bg-slate-50">
                    <pre className="overflow-x-auto whitespace-pre-wrap break-all text-[11px] text-slate-700">{JSON.stringify({ before: a.before, after: a.after }, null, 2)}</pre>
                  </td></tr>
                )}
              </Fragment>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </>
  );
}
