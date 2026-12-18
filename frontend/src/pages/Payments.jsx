import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Card, DecisionBadge, ErrorBox, Loading, StatusBadge, inr } from "../components/ui.jsx";

const FILTERS = [
  { label: "All", value: "" },
  { label: "Approved", value: "approved" },
  { label: "In review", value: "in_review" },
  { label: "Blocked", value: "blocked" },
];
const PAGE = 25;

// Simulated payments know the hidden answer, so we can mark the model's mistakes.
function truthFlag(p) {
  if (p.simulated_is_fraud === null || p.simulated_is_fraud === undefined) return null;
  const fraud = p.simulated_is_fraud === 1;
  if (fraud && p.status === "approved") return { text: "MISSED FRAUD", cls: "bg-rose-600 text-white" };
  if (!fraud && p.status === "blocked") return { text: "FALSE ALARM", cls: "bg-amber-500 text-white" };
  if (fraud) return { text: "fraud stopped", cls: "bg-emerald-50 text-emerald-700" };
  return null;
}

export default function Payments() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    const params = { limit: PAGE, offset: page * PAGE };
    if (status) params.status = status;
    setRows(null);
    api.payments(params).then(setRows).catch(setError);
  }, [status, page]);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Payments</h1>
        <p className="text-sm text-slate-500">Newest first. Click a payment to see why it was approved, reviewed or blocked. For simulated payments, “Model check” marks the model's mistakes.</p>
      </header>

      <div className="flex gap-2">
        {FILTERS.map((f) => (
          <button key={f.value} onClick={() => { setStatus(f.value); setPage(0); }}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${
              status === f.value ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"}`}>
            {f.label}
          </button>
        ))}
      </div>

      <ErrorBox error={error} />

      <Card>
        {!rows ? <Loading /> : rows.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">No payments yet. Go to Overview and simulate some.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-4">Payment</th>
                  <th className="py-2 pr-4">Customer</th>
                  <th className="py-2 pr-4 text-right">Amount</th>
                  <th className="py-2 pr-4">Method</th>
                  <th className="py-2 pr-4 text-right">Risk</th>
                  <th className="py-2 pr-4">Decision</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Top reason</th>
                  <th className="py-2">Model check</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-2 pr-4 font-mono text-xs">
                      <Link to={`/payments/${p.id}`} className="text-indigo-600 hover:underline">{p.id}</Link>
                    </td>
                    <td className="py-2 pr-4 text-slate-600">{p.customer_id}</td>
                    <td className="py-2 pr-4 text-right tabular-nums">{inr(p.amount)}</td>
                    <td className="py-2 pr-4 text-slate-600">{p.payment_method.replace("_", " ")}</td>
                    <td className="py-2 pr-4 text-right tabular-nums">{p.risk_score.toFixed(3)}</td>
                    <td className="py-2 pr-4"><DecisionBadge decision={p.decision} /></td>
                    <td className="py-2 pr-4"><StatusBadge status={p.status} /></td>
                    <td className="py-2 text-slate-600">{p.top_reasons[0]?.description}</td>
                    <td className="py-2">
                      {truthFlag(p) && <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${truthFlag(p).cls}`}>{truthFlag(p).text}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="mt-4 flex justify-between">
          <button disabled={page === 0} onClick={() => setPage(page - 1)}
            className="rounded-lg px-3 py-1.5 text-sm ring-1 ring-slate-200 disabled:opacity-40">← Newer</button>
          <span className="text-sm text-slate-500">Page {page + 1}</span>
          <button disabled={!rows || rows.length < PAGE} onClick={() => setPage(page + 1)}
            className="rounded-lg px-3 py-1.5 text-sm ring-1 ring-slate-200 disabled:opacity-40">Older →</button>
        </div>
      </Card>
    </div>
  );
}
