import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Stat, inr, pct } from "../components/ui.jsx";

const SEGMENT_LABELS = {
  payment_method: "Payment method", email_domain_risk: "Email domain risk", is_new_device: "New device",
  ip_country_mismatch: "IP country", account_age: "Account age", amount: "Amount",
};
const KIND_STYLE = {
  "Missed fraud (biggest amounts)": "bg-rose-50 text-rose-700 ring-rose-200",
  "Near miss": "bg-amber-50 text-amber-700 ring-amber-200",
  "False alarm": "bg-sky-50 text-sky-700 ring-sky-200",
  "Confident catch": "bg-emerald-50 text-emerald-700 ring-emerald-200",
};

export default function ModelEvidence() {
  const navigate = useNavigate();
  const [curves, setCurves] = useState(null);
  const [segment, setSegment] = useState("payment_method");
  const [errors, setErrors] = useState(null);
  const [cases, setCases] = useState(null);
  const [kind, setKind] = useState("Missed fraud (biggest amounts)");
  const [speed, setSpeed] = useState(null);
  const [timing, setTiming] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.prCurves().then(setCurves).catch(setError);
    api.cases().then(setCases).catch(setError);
  }, []);
  useEffect(() => { api.errorAnalysis(segment).then(setErrors).catch(setError); }, [segment]);

  const runBenchmark = async () => {
    setTiming(true);
    try { setSpeed(await api.benchmark(200)); } catch (e) { setError(e); } finally { setTiming(false); }
  };

  const shown = cases?.filter((c) => c.kind === kind) ?? [];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Model Evidence</h1>
        <p className="text-sm text-slate-500">
          Proof that the model is worth using: how it compares with a simple baseline, where it fails, its notable mistakes and how fast it is.
          All numbers use the validation payments; the test payments stay untouched.
        </p>
      </header>

      <ErrorBox error={error} />

      <Card title="Precision–recall: CatBoost vs Logistic Regression">
        {!curves ? <p className="py-10 text-center text-sm text-slate-500">Loading curves (re-fitting the baseline takes a few seconds)…</p> : (
          <>
            <ResponsiveContainer width="100%" height={320}>
              <LineChart data={curves.curve} margin={{ top: 10, right: 20, bottom: 20, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" dataKey="recall" domain={[0, 1]} tickFormatter={(v) => pct(v, 0)} tick={{ fontSize: 12 }}
                  label={{ value: "Recall (share of fraud caught)", position: "insideBottom", offset: -10, fontSize: 12 }} />
                <YAxis type="number" domain={[0, 1]} tickFormatter={(v) => pct(v, 0)} tick={{ fontSize: 12 }}
                  label={{ value: "Precision", angle: -90, position: "insideLeft", fontSize: 12 }} />
                <Tooltip formatter={(v) => pct(v)} labelFormatter={(v) => `Recall ${pct(v)}`} />
                <Legend verticalAlign="top" />
                <Line dataKey="catboost" name={`CatBoost (PR-AUC ${curves.pr_auc.catboost})`} stroke="#1d6b45" strokeWidth={2} dot={false} />
                <Line dataKey="logistic_regression" name={`Logistic Regression (PR-AUC ${curves.pr_auc.logistic_regression})`} stroke="#94a3b8" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
            <p className="text-xs text-slate-500">
              Higher is better. A random model would be a flat line at the fraud rate ({pct(curves.fraud_rate)}). The green curve staying above the grey one
              means CatBoost finds more fraud for the same number of false alarms.
            </p>
          </>
        )}
      </Card>

      <Card title="Where does the model fail?"
        action={
          <select value={segment} onChange={(e) => setSegment(e.target.value)} className="rounded-lg border border-slate-300 px-2 py-1 text-sm">
            {Object.entries(SEGMENT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        }>
        {errors && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-2">Group</th><th>Payments</th><th>Fraud</th><th>Fraud caught</th><th>Missed fraud</th><th>Missed ₹</th><th>False alarms</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {errors.rows.map((r) => (
                  <tr key={r.group}>
                    <td className="py-2 font-medium text-slate-800">{r.group}</td>
                    <td className="tabular-nums">{r.payments.toLocaleString("en-IN")}</td>
                    <td className="tabular-nums">{r.fraud} <span className="text-slate-400">({pct(r.fraud_rate)})</span></td>
                    <td className="tabular-nums">
                      {r.recall == null ? "—" : <span className={r.recall < 0.6 ? "font-semibold text-rose-600" : "text-slate-800"}>{pct(r.recall, 0)}</span>}
                    </td>
                    <td className="tabular-nums">{r.missed_fraud}</td>
                    <td className="tabular-nums">{inr(r.missed_fraud_amount)}</td>
                    <td className="tabular-nums">{r.false_alarm_rate == null ? "—" : pct(r.false_alarm_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500">Sorted weakest first. "Fraud caught" counts payments sent to review or blocked. Red = less than 60% caught.</p>
          </div>
        )}
      </Card>

      <Card title="Interesting cases">
        <div className="mb-4 flex flex-wrap gap-2">
          {Object.keys(KIND_STYLE).map((k) => (
            <button key={k} onClick={() => setKind(k)}
              className={`rounded-lg px-3 py-1.5 text-sm ring-1 ${kind === k ? KIND_STYLE[k] : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-50"}`}>{k}</button>
          ))}
        </div>
        {shown.length === 0 ? <p className="text-sm text-slate-500">No cases of this kind in the validation payments.</p> : (
          <>
            <p className="mb-3 text-sm text-slate-600">{shown[0].why}.</p>
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-2">Payment</th><th>Amount</th><th>Score</th><th>Truth</th><th></th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((c) => (
                  <tr key={c.payment_id}>
                    <td className="py-2 font-mono text-xs">{c.payment_id}</td>
                    <td className="tabular-nums">{inr(c.amount)}</td>
                    <td className="tabular-nums">{c.risk_score.toFixed(3)}</td>
                    <td>{c.is_fraud ? <span className="text-rose-600">Fraud · {c.fraud_pattern.replaceAll("_", " ")}</span> : <span className="text-emerald-700">Genuine</span>}</td>
                    <td className="text-right">
                      <button onClick={() => navigate("/risk-check", { state: { payment: c.features, from: `${c.kind}: ${c.payment_id}` } })}
                        className="rounded-lg px-2 py-1 text-xs font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">Open in Risk Check →</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </Card>

      <Card title="Inference speed"
        action={
          <button onClick={runBenchmark} disabled={timing}
            className="rounded-lg bg-brand-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-50">
            {timing ? "Timing 200 payments…" : "Run benchmark"}
          </button>
        }>
        {!speed ? <p className="text-sm text-slate-500">Times 200 real predictions, one at a time, as they would arrive at checkout.</p> : (
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Model only · p50" value={`${speed.model_only.p50_ms} ms`} tone="indigo" />
            <Stat label="Model only · p95" value={`${speed.model_only.p95_ms} ms`} />
            <Stat label="Full decision · p50" value={`${speed.full_decision.p50_ms} ms`} tone="indigo" hint="score + rules + SHAP reasons" />
            <Stat label="Full decision · p95" value={`${speed.full_decision.p95_ms} ms`} hint={`${speed.runs} payments timed`} />
          </div>
        )}
      </Card>
    </div>
  );
}
