import { useState } from "react";
import { api } from "../api.js";
import { Card, DecisionBadge, ErrorBox, inr } from "./ui.jsx";

// Score up to 1,000 payments from a CSV file at once. Nothing is saved.
export default function BatchScore() {
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const upload = async (file) => {
    if (!file) return;
    setBusy(true); setError(null);
    try { setResult(await api.scoreBatch(await file.text())); } catch (e) { setError(e); setResult(null); } finally { setBusy(false); }
  };
  const sample = async () => {
    const { csv } = await api.pulseSample();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    link.download = "payshield_batch_sample.csv";
    link.click();
  };

  return (
    <Card title="Batch scoring (CSV, up to 1,000 payments)"
      action={<div className="flex gap-3 text-sm">
        <button onClick={sample} className="text-indigo-600 hover:underline">Sample CSV</button>
        <label className="cursor-pointer rounded-lg px-3 py-1.5 font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50">
          {busy ? "Scoring…" : "Upload CSV"}
          <input type="file" accept=".csv" className="hidden" onChange={(e) => upload(e.target.files[0])} />
        </label>
      </div>}>
      <p className="text-xs text-slate-500">Needs the 12 feature columns. Add an <code>is_fraud</code> column (0/1) to also check how many frauds were caught.</p>
      <div className="mt-3"><ErrorBox error={error} /></div>
      {result && (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap gap-3 text-sm">
            {["APPROVE", "REVIEW", "BLOCK"].map((d) => (
              <span key={d} className="flex items-center gap-1"><DecisionBadge decision={d} /> {result.counts[d] || 0}</span>
            ))}
            {result.check && (
              <span className="text-slate-600">· caught {result.check.fraud_caught} of {result.check.fraud_in_file} frauds, {result.check.false_alarms} false alarms</span>
            )}
          </div>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b text-left text-xs uppercase text-slate-500">
                <th className="py-1">Row</th><th className="py-1 text-right">Amount</th><th className="py-1 text-right">Risk</th>
                <th className="py-1 pl-4">Decision</th><th className="py-1">Rules</th>{result.check && <th className="py-1">Truth</th>}
              </tr></thead>
              <tbody>
                {[...result.rows].sort((a, b) => b.risk_score - a.risk_score).map((r) => (
                  <tr key={r.row} className="border-b border-slate-100">
                    <td className="py-1">{r.row}</td>
                    <td className="py-1 text-right tabular-nums">{inr(r.amount)}</td>
                    <td className="py-1 text-right tabular-nums">{r.risk_score.toFixed(3)}</td>
                    <td className="py-1 pl-4"><DecisionBadge decision={r.decision} /></td>
                    <td className="py-1 text-xs">{r.rules.join(", ")}</td>
                    {result.check && <td className="py-1 text-xs">{r.is_fraud ? "fraud" : "ok"}</td>}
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
