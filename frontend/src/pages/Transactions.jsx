import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Card, DecisionBadge, ErrorBox, Loading, Stat, inr } from "../components/ui.jsx";

const PAGE = 50;

export default function Transactions() {
  const [filters, setFilters] = useState({ decision: "", truth: "", product: "", errors_only: false, sort: "risk" });
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const params = Object.fromEntries(Object.entries({ ...filters, limit: PAGE, offset }).filter(([, v]) => v !== "" && v !== false));
    api.ieeeTransactions(params).then((d) => { setData(d); setError(null); }).catch(setError);
  }, [filters, offset]);

  const set = (k, v) => { setFilters({ ...filters, [k]: v }); setOffset(0); };
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const s = data.summary;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Transactions · real validation data</h1>
        <p className="text-sm text-slate-500">
          {s.transactions.toLocaleString("en-IN")} real IEEE-CIS transactions the model never trained on, with the true label, the model's decision
          (review ≥ {data.thresholds.review}, block ≥ {data.thresholds.block}) and the estimated cost of each decision.
        </p>
      </header>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Approve / Review / Block" value={`${s.by_decision.APPROVE ?? 0} / ${s.by_decision.REVIEW ?? 0} / ${s.by_decision.BLOCK ?? 0}`} />
        <Stat label="Model errors" value={s.errors.toLocaleString("en-IN")} tone="red" hint="missed fraud + good customers blocked" />
        <Stat label="Missed fraud / good blocked" value={`${s.missed_fraud} / ${s.good_blocked}`} />
        <Stat label="Total estimated cost" value={inr(s.total_estimated_cost)} hint="amounts converted USD → INR" />
      </div>

      <Card>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Select label="Decision" value={filters.decision} onChange={(v) => set("decision", v)} options={[["", "All"], ["APPROVE", "Approve"], ["REVIEW", "Review"], ["BLOCK", "Block"]]} />
          <Select label="Truth" value={filters.truth} onChange={(v) => set("truth", v)} options={[["", "All"], ["fraud", "Fraud"], ["legit", "Legit"]]} />
          <Select label="Product" value={filters.product} onChange={(v) => set("product", v)} options={[["", "All"], ...data.products.map((p) => [p, p])]} />
          <Select label="Sort by" value={filters.sort} onChange={(v) => set("sort", v)} options={[["risk", "Risk score"], ["cost", "Cost"], ["amount", "Amount"], ["time", "Time"]]} />
          <label className="flex items-center gap-2"><input type="checkbox" checked={filters.errors_only} onChange={(e) => set("errors_only", e.target.checked)} /> Only MODEL ERRORS</label>
          <span className="ml-auto text-slate-500">{data.matching.toLocaleString("en-IN")} matching</span>
        </div>
      </Card>

      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-sm [&_td]:px-2 [&_th]:px-2">
            <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="py-2">TransactionID</th><th>Day</th><th className="text-right">Amount</th><th>Product</th><th>Card</th><th>Email</th>
                <th className="text-right">Risk</th><th>@0.5</th><th>Decision</th><th>Truth</th><th className="text-right">Est. cost</th><th></th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.rows.map((r) => (
                <tr key={r.TransactionID} className={r.error ? "bg-rose-50/60" : ""}>
                  <td className="py-1.5 font-mono text-xs">{r.TransactionID}</td>
                  <td className="tabular-nums">{r.day}</td>
                  <td className="text-right tabular-nums">${r.TransactionAmt.toFixed(2)}</td>
                  <td>{r.ProductCD}</td>
                  <td>{[r.card4, r.card6].filter(Boolean).join(" · ")}</td>
                  <td className="text-xs">{r.P_emaildomain ?? "—"}</td>
                  <td className="text-right tabular-nums">{r.risk_score.toFixed(3)}</td>
                  <td>{r.model_class_at_0_5 ? "fraud" : "ok"}</td>
                  <td><DecisionBadge decision={r.decision} /></td>
                  <td>{r.isFraud ? <span className="text-rose-700">fraud</span> : <span className="text-slate-600">legit</span>}</td>
                  <td className="text-right tabular-nums">{inr(r.estimated_cost)}</td>
                  <td>{r.error && <span className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-semibold text-white" title={r.error}>MODEL ERROR</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3 flex items-center justify-between text-sm">
          <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}
            className="rounded-lg px-3 py-1.5 ring-1 ring-slate-200 disabled:opacity-40">← Previous</button>
          <span className="text-slate-500">{offset + 1}–{Math.min(offset + PAGE, data.matching)} of {data.matching.toLocaleString("en-IN")}</span>
          <button disabled={offset + PAGE >= data.matching} onClick={() => setOffset(offset + PAGE)}
            className="rounded-lg px-3 py-1.5 ring-1 ring-slate-200 disabled:opacity-40">Next →</button>
        </div>
        <p className="mt-2 text-xs text-slate-500">MODEL ERROR = fraud that was approved, or an honest customer who was blocked. Reviews are not counted as errors: a person checks them.</p>
      </Card>
    </div>
  );
}

function Select({ label, value, onChange, options }) {
  return (
    <label className="flex items-center gap-2 text-slate-600">{label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="rounded-lg border border-slate-300 px-2 py-1 text-slate-900">
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}
