import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, Stat, inr, pct } from "../components/ui.jsx";
import ModelInsights from "../components/ModelInsights.jsx";

const STATUS_COLORS = { approved: "#10b981", in_review: "#f59e0b", blocked: "#f43f5e" };

export default function Overview() {
  const [stats, setStats] = useState(null);
  const [model, setModel] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      setError(null);
      const [s, m] = await Promise.all([api.stats(), api.model()]);
      setStats(s);
      setModel(m);
    } catch (e) {
      setError(e);
    }
  };

  useEffect(() => { load(); }, []);

  const simulate = async (count) => {
    setBusy(true);
    try {
      setStats(await api.simulate(count));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  if (!stats && !error) return <Loading />;

  const s = stats || { total: 0, by_status: {}, amount_by_status: {}, review_queue: 0, avg_risk_score: 0 };
  const chart = ["approved", "in_review", "blocked"].map((status) => ({
    status: status.replace("_", " "),
    key: status,
    payments: s.by_status[status] || 0,
    amount: s.amount_by_status[status] || 0,
  }));

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Overview</h1>
          <p className="text-sm text-slate-500">Every payment is scored before it goes through: approve, review or block.</p>
        </div>
        <div className="flex gap-2">
          {[100, 500].map((n) => (
            <button key={n} onClick={() => simulate(n)} disabled={busy}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50">
              {busy ? "Simulating…" : `Simulate ${n} payments`}
            </button>
          ))}
        </div>
      </header>

      <ErrorBox error={error} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label="Payments" value={s.total.toLocaleString("en-IN")} />
        <Stat label="Approved" tone="green" value={(s.by_status.approved || 0).toLocaleString("en-IN")} hint={inr(s.amount_by_status.approved)} />
        <Stat label="In review" tone="amber" value={s.review_queue.toLocaleString("en-IN")} hint={inr(s.amount_by_status.in_review)} />
        <Stat label="Blocked" tone="red" value={(s.by_status.blocked || 0).toLocaleString("en-IN")} hint={inr(s.amount_by_status.blocked)} />
        <Stat label="Avg risk score" tone="indigo" value={s.avg_risk_score.toFixed(3)} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Payments by status">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="status" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="payments" radius={[6, 6, 0, 0]}>
                {chart.map((row) => <Cell key={row.key} fill={STATUS_COLORS[row.key]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Money by status">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="status" tick={{ fontSize: 12 }} />
              <YAxis tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} tick={{ fontSize: 12 }} />
              <Tooltip formatter={(v) => inr(v)} />
              <Bar dataKey="amount" radius={[6, 6, 0, 0]}>
                {chart.map((row) => <Cell key={row.key} fill={STATUS_COLORS[row.key]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      {model && (
        <Card title="Live fraud model">
          <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div><p className="text-slate-500">Model</p><p className="font-medium">CatBoost (baseline: Logistic Regression)</p></div>
            <div><p className="text-slate-500">Thresholds</p><p className="font-medium">Review ≥ {model.thresholds.review} · Block ≥ {model.thresholds.block}</p></div>
            <div><p className="text-slate-500">Test PR-AUC</p><p className="font-medium">{model.test.pr_auc} (random ≈ {model.test.fraud_rate})</p></div>
            <div><p className="text-slate-500">Top-1% precision</p><p className="font-medium">{pct(model.test.precision_top_1pct, 0)} of flagged are fraud</p></div>
          </div>
          <p className="mt-3 text-xs text-slate-500">Trained on {model.data}. Merchant rules active: {model.rules.map((r) => r.id).join(", ")}.</p>
        </Card>
      )}

      <ModelInsights />
    </div>
  );
}
