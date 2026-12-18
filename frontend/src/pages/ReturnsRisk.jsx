import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Card, ErrorBox, RiskBar, Stat, inr, pct } from "../components/ui.jsx";

const PRESETS = {
  "Normal buyer": { order_value: 900, items_in_order: 1, same_item_sizes: 1, past_orders_90d: 3, past_return_rate_90d: 0.05, account_age_days: 900, discount_pct: 10, is_sale_event: 0, category: "books", payment_type: "prepaid", pincode_risk: "low" },
  "Serial returner": { order_value: 4000, items_in_order: 2, same_item_sizes: 1, past_orders_90d: 9, past_return_rate_90d: 0.7, account_age_days: 300, discount_pct: 20, is_sale_event: 0, category: "fashion", payment_type: "prepaid", pincode_risk: "low" },
  "Size bracketing": { order_value: 5200, items_in_order: 3, same_item_sizes: 3, past_orders_90d: 4, past_return_rate_90d: 0.35, account_age_days: 400, discount_pct: 15, is_sale_event: 0, category: "fashion", payment_type: "prepaid", pincode_risk: "low" },
  "Sale wardrobing": { order_value: 9500, items_in_order: 1, same_item_sizes: 1, past_orders_90d: 2, past_return_rate_90d: 0.4, account_age_days: 250, discount_pct: 40, is_sale_event: 1, category: "fashion", payment_type: "prepaid", pincode_risk: "medium" },
  "Risky COD": { order_value: 2500, items_in_order: 1, same_item_sizes: 1, past_orders_90d: 0, past_return_rate_90d: 0, account_age_days: 5, discount_pct: 10, is_sale_event: 0, category: "electronics", payment_type: "cod", pincode_risk: "high" },
};
const NUMBERS = [
  ["order_value", "Order value (₹)", 1], ["items_in_order", "Items in order", 1], ["same_item_sizes", "Sizes of same item", 1],
  ["past_orders_90d", "Orders in last 90 days", 1], ["past_return_rate_90d", "Past return rate (0-1)", 0.05],
  ["account_age_days", "Account age (days)", 1], ["discount_pct", "Discount %", 1],
];
const SELECTS = [
  ["category", "Category", ["fashion", "electronics", "home", "beauty", "books"]],
  ["payment_type", "Payment", ["prepaid", "cod"]],
  ["pincode_risk", "Delivery area risk", ["low", "medium", "high"]],
];
const ACTION_STYLE = {
  ALLOW: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  INSPECT: "bg-amber-50 text-amber-700 ring-amber-200",
  RESTRICT: "bg-rose-50 text-rose-700 ring-rose-200",
};

export default function ReturnsRisk() {
  const [model, setModel] = useState(null);
  const [form, setForm] = useState(PRESETS["Serial returner"]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => { api.returnsModel().then(setModel).catch(setError); }, []);
  const set = (k, v) => setForm({ ...form, [k]: v });
  const check = () => api.scoreReturn(form).then((r) => { setResult(r); setError(null); }).catch(setError);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Returns Risk</h1>
        <p className="text-sm text-slate-500">
          A second model: will this order end in an abusive return? (serial returning, size bracketing, wear-once-and-return, COD refusals)
        </p>
      </header>

      <ErrorBox error={error} />

      {model && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="CatBoost vs baseline (val PR-AUC)" value={`${model.validation.catboost.pr_auc} vs ${model.validation.logistic_regression.pr_auc}`}
            tone="indigo" hint={`random ≈ ${model.test.fraud_rate}`} />
          <Stat label="Test PR-AUC" value={model.test.pr_auc} hint="newest orders, used once" />
          <Stat label="Abuse caught (test)" value={pct(model.test_cost.abuse_caught_rate, 0)} tone="green"
            hint={`inspect ${pct(model.test_cost.inspect_rate)} · restrict ${pct(model.test_cost.restrict_rate)}`} />
          <Stat label="Cost vs allowing every return" value={inr(model.test_cost.total_cost)} tone="green"
            hint={`instead of ${inr(model.test_cost_allow_all.total_cost)} (${pct(1 - model.test_cost.total_cost / model.test_cost_allow_all.total_cost, 0)} lower)`} />
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {Object.keys(PRESETS).map((name) => (
          <button key={name} onClick={() => { setForm(PRESETS[name]); setResult(null); }}
            className="rounded-lg bg-white px-3 py-1.5 text-sm text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">{name}</button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Order">
          <div className="grid grid-cols-2 gap-3">
            {NUMBERS.map(([k, label, step]) => (
              <label key={k} className="text-sm">
                <span className="text-slate-600">{label}</span>
                <input type="number" step={step} value={form[k]} onChange={(e) => set(k, Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5" />
              </label>
            ))}
            {SELECTS.map(([k, label, options]) => (
              <label key={k} className="text-sm">
                <span className="text-slate-600">{label}</span>
                <select value={form[k]} onChange={(e) => set(k, e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5">
                  {options.map((o) => <option key={o}>{o}</option>)}
                </select>
              </label>
            ))}
            <label className="mt-6 flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={form.is_sale_event === 1} onChange={(e) => set("is_sale_event", e.target.checked ? 1 : 0)} />
              Bought during a sale
            </label>
          </div>
          <button onClick={check} className="mt-5 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800">
            Check return risk
          </button>
        </Card>

        <Card title="Decision">
          {!result ? <p className="py-10 text-center text-sm text-slate-500">Pick an example, then press “Check return risk”.</p> : (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <p className="text-4xl font-semibold tabular-nums">{result.return_risk.toFixed(3)}</p>
                <span className={`rounded-full px-3 py-1 text-sm font-semibold ring-1 ${ACTION_STYLE[result.action]}`}>{result.action}</span>
              </div>
              <RiskBar score={result.return_risk} review={result.thresholds.inspect} block={result.thresholds.restrict} />
              <p className="text-sm text-slate-700">{result.action_text}</p>
              <ul className="space-y-2">
                {result.top_reasons.map((r) => (
                  <li key={r.feature} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm">
                    <span>{r.description}</span>
                    <span className={r.effect === "raises risk" ? "text-rose-600" : "text-emerald-600"}>
                      {r.effect === "raises risk" ? "▲" : "▼"} {r.effect}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-slate-500">Inspect from {result.thresholds.inspect} · Restrict from {result.thresholds.restrict} (cheapest pair on validation, max 10% of orders inspected).</p>
            </div>
          )}
        </Card>
      </div>

      <ReturnsBatch />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Score many orders at once from a CSV (nothing is saved)
// ---------------------------------------------------------------------------
function ReturnsBatch() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const upload = async (file) => {
    if (!file) return;
    setBusy(true); setError(null);
    try { setResult(await api.returnsBatch(await file.text())); } catch (e) { setError(e); setResult(null); } finally { setBusy(false); }
  };
  const sample = async () => {
    const { csv } = await api.returnsSample();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    link.download = "payshield_returns_sample.csv";
    link.click();
  };

  return (
    <Card title="Batch scoring (CSV, up to 2,000 orders)"
      action={<div className="flex gap-3 text-sm">
        <button onClick={sample} className="text-brand-700 hover:underline">Sample CSV</button>
        <label className="cursor-pointer rounded-lg px-3 py-1.5 font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">
          {busy ? "Scoring…" : "Upload CSV"}
          <input type="file" accept=".csv" className="hidden" onChange={(e) => upload(e.target.files[0])} />
        </label>
      </div>}>
      <p className="text-xs text-slate-500">
        Needs the 11 order columns shown above. Add an <code>is_abusive_return</code> column (0/1) to also check how much abuse was caught.
        The sample has 300 fresh orders the model has never seen.
      </p>
      <div className="mt-3"><ErrorBox error={error} /></div>
      {result && (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            {["ALLOW", "INSPECT", "RESTRICT"].map((a) => (
              <span key={a} className="flex items-center gap-1">
                <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${ACTION_STYLE[a]}`}>{a}</span> {result.counts[a]}
              </span>
            ))}
            <span className="text-slate-600">· {inr(result.value_flagged)} of orders flagged</span>
            {result.check && (
              <span className="text-slate-600">· caught {result.check.abuse_caught} of {result.check.abuse_in_file} abusive returns, {result.check.false_alarms} false alarms</span>
            )}
          </div>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-xs uppercase text-slate-500">
                <th className="py-1">Order</th><th className="py-1">Category</th><th className="py-1 text-right">Value</th>
                <th className="py-1 text-right">Risk</th><th className="py-1 pl-4">Action</th>{result.check && <th className="py-1">Truth</th>}
              </tr></thead>
              <tbody>
                {[...result.rows].sort((a, b) => b.return_risk - a.return_risk).map((r) => (
                  <tr key={r.row} className="border-b border-slate-100">
                    <td className="py-1 font-mono text-xs">{r.order_id}</td>
                    <td className="py-1">{r.category}</td>
                    <td className="py-1 text-right tabular-nums">{inr(r.order_value)}</td>
                    <td className="py-1 text-right tabular-nums">{r.return_risk.toFixed(3)}</td>
                    <td className="py-1 pl-4"><span className={`rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${ACTION_STYLE[r.action]}`}>{r.action}</span></td>
                    {result.check && <td className="py-1 text-xs">{r.is_abusive_return ? "abuse" : "ok"}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Card>
  );
}
