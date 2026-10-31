import { Bell, Briefcase, FileText, Inbox, RefreshCw, ScanLine } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button, Card, Empty, ErrorNote, LEVEL_COLOR, LEVELS, Loading, PageHeader, Pill, StatCard } from "../../components/ui";
import { api, type Stats } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { fmtDay, titleCase, useLoad } from "../../lib/hooks";
import { navigate } from "../../lib/router";

export function DashboardPage() {
  const { user } = useAuth();
  const { data: s, error, loading, reload } = useLoad(() => api<Stats>("/stats"));
  if (loading && !s) return <Loading />;
  if (!s) return <ErrorNote>{error}</ErrorNote>;

  const donut = LEVELS.map((l) => ({ name: l, value: s.risk_distribution[l] || 0 })).filter((d) => d.value);
  const cats = Object.entries(s.categories).map(([k, v]) => ({ name: titleCase(k), value: v })).sort((a, b) => b.value - a.value);
  const daily = s.daily.map((d) => ({ ...d, day: fmtDay(d.date) }));
  const anyDaily = s.daily.some((d) => d.Low + d.Medium + d.High + d.Critical > 0);

  return (
    <>
      <PageHeader eyebrow="Investigation console" title="Dashboard" subtitle={`Signed in as ${user?.name} · live figures from the database`}
        actions={<Button variant="secondary" size="sm" onClick={reload} busy={loading}><RefreshCw className="h-3.5 w-3.5" />Refresh</Button>} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Waiting for review" value={s.review_queue} icon={<Inbox className="h-5 w-5" />} tone="orange" onClick={() => navigate("/staff/queue")} />
        <StatCard label="New alerts" value={s.new_alerts} icon={<Bell className="h-5 w-5" />} tone="red" onClick={() => navigate("/staff/alerts")} />
        <StatCard label="Open cases" value={s.open_cases} icon={<Briefcase className="h-5 w-5" />} onClick={() => navigate("/staff/cases")} />
        <StatCard label="Items analysed" value={s.items_total} icon={<ScanLine className="h-5 w-5" />} tone="slate" onClick={() => navigate("/staff/queue?status=all")} />
        <StatCard label="Citizen reports" value={s.reports_total} icon={<FileText className="h-5 w-5" />} tone="emerald" onClick={() => navigate("/staff/reports")} />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card title="Items analysed per day (last 30 days)" className="min-w-0 xl:col-span-2">
          {anyDaily ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={daily} margin={{ top: 4, right: 8, left: -18, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#E2E8F0" />
                  <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#64748B" }} interval={4} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748B" }} tickLine={false} axisLine={false} />
                  <Tooltip cursor={{ fill: "#EEF2FF" }} />
                  <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                  {LEVELS.map((l) => <Bar key={l} dataKey={l} stackId="a" fill={LEVEL_COLOR[l]} maxBarSize={22} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <Empty title="No items in the last 30 days" hint="Reports, bot checks and monitored posts appear here." />}
        </Card>
        <Card title="Risk distribution">
          {donut.length ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={donut} dataKey="value" nameKey="name" innerRadius={60} outerRadius={95} paddingAngle={2} label={({ name, value }) => `${name} ${value}`}>
                    {donut.map((d) => <Cell key={d.name} fill={LEVEL_COLOR[d.name as keyof typeof LEVEL_COLOR]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : <Empty title="No data yet" />}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2 xl:grid-cols-3">
        <Card title="Scam categories">
          {cats.length ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={cats} layout="vertical" margin={{ left: 24, right: 16 }}>
                  <XAxis type="number" allowDecimals={false} hide />
                  <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 12, fill: "#334155" }} tickLine={false} axisLine={false} />
                  <Tooltip cursor={{ fill: "#EEF2FF" }} />
                  <Bar dataKey="value" fill="#4F46E5" radius={[0, 6, 6, 0]} maxBarSize={20} label={{ position: "right", fontSize: 12, fill: "#334155" }} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <Empty title="No categories yet" />}
        </Card>
        <Card title="Most frequent indicators" pad={false}>
          {s.top_indicators.length ? (
            <table className="tbl"><tbody>{s.top_indicators.map((t) => (
              <tr key={t.rule}><td>{t.rule}</td><td className="text-right font-mono font-semibold">{t.hits}</td></tr>
            ))}</tbody></table>
          ) : <Empty title="No rule hits yet" />}
        </Card>
        <Card title="Repeated identifiers" pad={false}>
          {s.repeated_entities.length ? (
            <table className="tbl"><tbody>{s.repeated_entities.map((e) => (
              <tr key={e.type + e.value} className="row-link" onClick={() => navigate(`/staff/search?q=${encodeURIComponent(e.value)}`)}>
                <td><Pill>{titleCase(e.type)}</Pill></td><td className="font-mono text-xs">{e.value}</td><td className="text-right text-xs text-slate-500">{e.items} items</td>
              </tr>
            ))}</tbody></table>
          ) : <Empty title="No phone, UPI or domain seen twice yet" />}
        </Card>
      </div>
    </>
  );
}
