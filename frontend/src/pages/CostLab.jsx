import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Stat, inr, pct } from "../components/ui.jsx";

export default function CostLab() {
  const [params, setParams] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [capacity, setCapacity] = useState(0.05);
  const [searching, setSearching] = useState(false);

  // Start from the live thresholds
  useEffect(() => {
    api.model()
      .then((m) => setParams({ review: m.thresholds.review, block: m.thresholds.block, margin_rate: 0.2, chargeback_fee: 500, review_cost: 150 }))
      .catch(setError);
  }, []);

  // Re-run the what-if every time a slider moves (small delay so we don't spam the API)
  useEffect(() => {
    if (!params) return;
    if (params.review >= params.block) { setError(new Error("Review threshold must be below block threshold.")); return; }
    const timer = setTimeout(() => {
      api.costLab(params).then((d) => { setData(d); setError(null); }).catch(setError);
    }, 200);
    return () => clearTimeout(timer);
  }, [params]);

  if (!params) return <ErrorBox error={error} />;
  const set = (key, value) => setParams({ ...params, [key]: Number(value) });

  // Ask the API for the cheapest thresholds that fit the analysts' review capacity
  const findCheapest = async () => {
    setSearching(true);
    try {
      const best = await api.optimalThresholds({ max_review_rate: capacity, margin_rate: params.margin_rate,
        chargeback_fee: params.chargeback_fee, review_cost: params.review_cost });
      setParams({ ...params, review: best.review_threshold, block: best.block_threshold });
    } catch (e) { setError(e); } finally { setSearching(false); }
  };

  const chart = data && [
    ["Approve everything", data.approve_everything],
    ["Live thresholds", data.live_thresholds],
    ["Your thresholds", data.chosen],
  ].map(([name, r]) => ({ name, "Fraud loss": r.fraud_loss, "False declines": r.false_decline_cost, "Review cost": r.review_cost }));

  const saving = data ? data.approve_everything.total_cost - data.chosen.total_cost : 0;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Cost Lab</h1>
        <p className="text-sm text-slate-500">
          Move the thresholds and cost assumptions and see the rupee impact on {data?.payments.toLocaleString("en-IN") ?? "…"} validation payments.
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Thresholds">
          <Slider label="Review if score ≥" value={params.review} min={0.01} max={0.9} step={0.005} onChange={(v) => set("review", v)} />
          <Slider label="Block if score ≥" value={params.block} min={0.02} max={0.99} step={0.005} onChange={(v) => set("block", v)} />
          <h3 className="mt-5 mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Cost assumptions</h3>
          <Slider label="Profit margin lost per wrongly blocked payment" value={params.margin_rate} min={0.05} max={0.5} step={0.01}
            format={(v) => pct(v, 0)} onChange={(v) => set("margin_rate", v)} />
          <Slider label="Chargeback fee" value={params.chargeback_fee} min={0} max={2000} step={50} format={inr} onChange={(v) => set("chargeback_fee", v)} />
          <Slider label="Cost of one manual review" value={params.review_cost} min={0} max={1000} step={10} format={inr} onChange={(v) => set("review_cost", v)} />
          <h3 className="mt-5 mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Analyst capacity</h3>
          <Slider label="Max share of payments sent to review" value={capacity} min={0.005} max={0.2} step={0.005}
            format={(v) => pct(v)} onChange={(v) => setCapacity(Number(v))} />
          <button onClick={findCheapest} disabled={searching}
            className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50">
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
                <Stat label="Fraud caught" value={pct(data.chosen.fraud_caught_rate, 0)} tone="green" />
                <Stat label="Review / Block rate" value={`${pct(data.chosen.review_rate)} / ${pct(data.chosen.block_rate)}`}
                  hint={`${data.chosen.good_customers_blocked} good customers blocked`} />
              </div>
              <Card title="Where the money goes">
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={chart}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis tickFormatter={(v) => `₹${(v / 100000).toFixed(1)}L`} tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v) => inr(v)} />
                    <Legend />
                    <Bar dataKey="Fraud loss" stackId="c" fill="#f43f5e" />
                    <Bar dataKey="False declines" stackId="c" fill="#f59e0b" />
                    <Bar dataKey="Review cost" stackId="c" fill="#6366f1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
                <p className="mt-2 text-xs text-slate-500">
                  Live thresholds (review ≥ {data.live_thresholds.review}, block ≥ {data.live_thresholds.block}) were picked automatically as the cheapest
                  pair with at most 5% of payments sent to review.
                </p>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function Slider({ label, value, min, max, step, onChange, format = (v) => Number(v).toFixed(3) }) {
  return (
    <label className="mb-4 block text-sm">
      <div className="flex justify-between text-slate-600">
        <span>{label}</span>
        <span className="font-medium tabular-nums text-slate-900">{format(value)}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(e.target.value)} className="mt-1 w-full accent-indigo-600" />
    </label>
  );
}
