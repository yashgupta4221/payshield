import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Stat, inr, pct } from "../components/ui.jsx";

const ASSUMPTION_KEYS = ["margin_rate", "chargeback_fee", "review_cost", "review_catch_rate", "review_dropout_rate"];

export default function CostLab() {
  const [params, setParams] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [data, setData] = useState(null);
  const [sensitivity, setSensitivity] = useState(null);
  const [error, setError] = useState(null);
  const [capacity, setCapacity] = useState(0.05);
  const [searching, setSearching] = useState(false);

  // Start from the live thresholds and merchant B (the moderate default)
  useEffect(() => {
    Promise.all([api.model(), api.scenarios()])
      .then(([m, sc]) => {
        setScenarios(sc);
        const b = sc.find((s) => s.id === "B");
        setParams({ review: m.thresholds.review, block: m.thresholds.block, ...pick(b) });
      })
      .catch(setError);
  }, []);

  // Re-run the what-if every time a slider moves (small delay so we don't spam the API)
  useEffect(() => {
    if (!params) return;
    if (params.review >= params.block) { setError(new Error("Review threshold must be below block threshold.")); return; }
    const timer = setTimeout(() => {
      api.costLab(params).then((d) => { setData(d); setError(null); }).catch(setError);
      api.sensitivity({ review: params.review, block: params.block, max_review_rate: capacity }).then(setSensitivity).catch(setError);
    }, 250);
    return () => clearTimeout(timer);
  }, [params, capacity]);

  if (!params) return <ErrorBox error={error} />;
  const set = (key, value) => setParams({ ...params, [key]: Number(value) });
  const activeScenario = scenarios.find((s) => ASSUMPTION_KEYS.every((k) => Math.abs(s[k] - params[k]) < 1e-9))?.id;

  // Ask the API for the cheapest thresholds that fit the analysts' review capacity
  const findCheapest = async () => {
    setSearching(true);
    try {
      const best = await api.optimalThresholds({ max_review_rate: capacity, ...pick(params) });
      setParams({ ...params, review: best.review_threshold, block: best.block_threshold });
    } catch (e) { setError(e); } finally { setSearching(false); }
  };

  const chart = data && [
    ["Approve everything", data.approve_everything],
    ["Live thresholds", data.live_thresholds],
    ["Your thresholds", data.chosen],
  ].map(([name, r]) => ({ name, "Fraud loss": r.fraud_loss, "False declines": r.false_decline_cost, "Review cost": r.review_cost }));

  const saving = data ? data.approve_everything.total_cost - data.chosen.total_cost : 0;
  const risk = sensitivity?.residual_risk;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Cost Lab</h1>
        <p className="text-sm text-slate-500">
          Move the thresholds and cost assumptions and see the rupee impact on {data?.payments.toLocaleString("en-IN") ?? "…"} validation payments.
        </p>
      </header>

      <Card title="Merchant scenario">
        <div className="grid gap-3 md:grid-cols-3">
          {scenarios.map((s) => (
            <button key={s.id} onClick={() => setParams({ ...params, ...pick(s) })}
              className={`rounded-lg p-3 text-left ring-1 transition ${activeScenario === s.id ? "bg-brand-50 ring-brand-600" : "bg-white ring-slate-200 hover:bg-slate-50"}`}>
              <p className="text-sm font-semibold text-slate-900">{s.id} · {s.name}</p>
              <p className="mt-1 text-xs text-slate-500">
                margin {pct(s.margin_rate, 0)} · chargeback {inr(s.chargeback_fee)} · review {inr(s.review_cost)} · analysts catch {pct(s.review_catch_rate, 0)}
              </p>
            </button>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Thresholds">
          <Slider label="Review if score ≥" value={params.review} min={0.01} max={0.9} step={0.005} onChange={(v) => set("review", v)} />
          <Slider label="Block if score ≥" value={params.block} min={0.02} max={0.99} step={0.005} onChange={(v) => set("block", v)} />
          <h3 className="mt-5 mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Cost assumptions</h3>
          <Slider label="Profit margin lost per wrongly blocked payment" value={params.margin_rate} min={0.02} max={0.8} step={0.01}
            format={(v) => pct(v, 0)} onChange={(v) => set("margin_rate", v)} />
          <Slider label="Chargeback fee" value={params.chargeback_fee} min={0} max={2000} step={50} format={inr} onChange={(v) => set("chargeback_fee", v)} />
          <Slider label="Cost of one manual review" value={params.review_cost} min={0} max={1000} step={10} format={inr} onChange={(v) => set("review_cost", v)} />
          <Slider label="Analysts catch this share of fraud they review" value={params.review_catch_rate} min={0.5} max={1} step={0.01}
            format={(v) => pct(v, 0)} onChange={(v) => set("review_catch_rate", v)} />
          <Slider label="Good customers who give up while waiting for review" value={params.review_dropout_rate} min={0} max={0.3} step={0.01}
            format={(v) => pct(v, 0)} onChange={(v) => set("review_dropout_rate", v)} />
          <h3 className="mt-5 mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Analyst capacity</h3>
          <Slider label="Max share of payments sent to review" value={capacity} min={0.005} max={0.2} step={0.005}
            format={(v) => pct(v)} onChange={(v) => setCapacity(Number(v))} />
          <button onClick={findCheapest} disabled={searching}
            className="w-full rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-50">
            {searching ? "Searching…" : "Find the cheapest thresholds for this capacity"}
          </button>
        </Card>

        <div className="space-y-6 lg:col-span-2">
          <ErrorBox error={error} />
          {data && (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Stat label="Total cost" value={inr(data.chosen.total_cost)} tone="indigo" />
                <Stat label="Saved vs approve-all" value={inr(saving)} tone={saving > 0 ? "green" : "red"}
                  hint={pct(saving / data.approve_everything.total_cost, 0) + " lower"} />
                <Stat label="Fraud caught · count / ₹" value={`${pct(data.chosen.fraud_caught_rate, 0)} / ${pct(data.chosen.fraud_amount_caught_rate, 0)}`} tone="green"
                  hint="by number of frauds / by rupee value" />
                <Stat label="Review / Block rate" value={`${pct(data.chosen.review_rate)} / ${pct(data.chosen.block_rate)}`}
                  hint={`${data.chosen.good_customers_blocked} good customers blocked`} />
              </div>
              <Card title="Where the money goes">
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={chart}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis tickFormatter={(v) => `₹${(v / 100000).toFixed(1)}L`} tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v) => inr(v)} />
                    <Legend />
                    <Bar dataKey="Fraud loss" stackId="c" fill="#b4233c" />
                    <Bar dataKey="False declines" stackId="c" fill="#c27c0e" />
                    <Bar dataKey="Review cost" stackId="c" fill="#1d6b45" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
                <p className="mt-2 text-xs text-slate-500">
                  Live thresholds (review ≥ {data.live_thresholds.review}, block ≥ {data.live_thresholds.block}) were picked automatically as the cheapest
                  pair with at most 5% of payments sent to review.
                </p>
              </Card>
            </>
          )}

          {sensitivity && (
            <Card title="Residual risk and sensitivity">
              <div className="mb-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
                <Stat label="Fraud still approved" value={risk.fraud_approved_count} tone="red" />
                <Stat label="Its rupee value" value={inr(risk.fraud_approved_amount)} tone="red" hint={`${pct(risk.share_of_fraud_amount_missed, 0)} of all fraud ₹`} />
                <Stat label="Biggest missed fraud" value={inr(risk.largest_missed_fraud)} />
                <Stat label="Thresholds tested" value={`${sensitivity.thresholds.review} / ${sensitivity.thresholds.block}`} hint="review / block" />
              </div>
              <p className="mb-2 text-sm text-slate-600">
                What if this merchant is really A, B or C? <b>Regret</b> is the extra money these thresholds cost compared with the best thresholds for that merchant.
              </p>
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr><th className="py-2">Merchant</th><th>Cost with these</th><th>Best possible</th><th>Best thresholds</th><th>Regret</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sensitivity.scenarios.map((s) => (
                    <tr key={s.scenario}>
                      <td className="py-2 font-medium text-slate-800">{s.scenario} · {s.name.split(" (")[0]}</td>
                      <td className="tabular-nums">{inr(s.cost_with_these_thresholds)}</td>
                      <td className="tabular-nums">{inr(s.best_possible_cost)}</td>
                      <td className="tabular-nums">{s.best_thresholds.review} / {s.best_thresholds.block}</td>
                      <td className={`tabular-nums font-medium ${s.regret_pct > 0.1 ? "text-rose-600" : s.regret_pct > 0.02 ? "text-amber-700" : "text-emerald-700"}`}>
                        {inr(s.regret)} ({pct(s.regret_pct, 0)})
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-slate-500">Green = robust (under 2% extra). Red = over 10% extra: pick that merchant's own thresholds instead.</p>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

const pick = (o) => Object.fromEntries(ASSUMPTION_KEYS.map((k) => [k, o[k]]));

function Slider({ label, value, min, max, step, onChange, format = (v) => Number(v).toFixed(3) }) {
  return (
    <label className="mb-4 block text-sm">
      <div className="flex justify-between text-slate-600">
        <span>{label}</span>
        <span className="font-medium tabular-nums text-slate-900">{format(value)}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(e.target.value)} className="mt-1 w-full accent-brand-700" />
    </label>
  );
}
