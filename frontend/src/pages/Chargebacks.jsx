import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, Stat, inr, pct } from "../components/ui.jsx";

export const CB_STATUS = {
  open: "bg-amber-50 text-amber-700 ring-amber-200",
  submitted: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  won: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  lost: "bg-rose-50 text-rose-700 ring-rose-200",
  accepted: "bg-slate-100 text-slate-600 ring-slate-200",
};
const REASON = { fraud: "Fraud", not_received: "Not received", not_as_described: "Not as described",
  duplicate: "Duplicate", cancelled: "Cancelled" };

const daysLeft = (iso) => Math.ceil((new Date(iso) - Date.now()) / 86_400_000);

export default function Chargebacks() {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = () => api.chargebacks(filter).then(setData).catch(setError);
  useEffect(() => { load(); }, [filter]);

  const simulate = async () => {
    setBusy(true);
    try { await api.simulateChargebacks(15); await load(); } catch (e) { setError(e); } finally { setBusy(false); }
  };

  if (!data && !error) return <Loading />;
  const s = data?.stats;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Chargebacks</h1>
          <p className="text-sm text-slate-500">Customers disputing approved payments. Collect evidence before the deadline, or accept and refund.</p>
        </div>
        <button onClick={simulate} disabled={busy}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50">
          {busy ? "Opening…" : "Simulate 15 disputes"}
        </button>
      </header>

      <ErrorBox error={error} />

      {s && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Disputes" value={s.total} />
          <Stat label="Open (money at risk)" value={s.by_status.open?.count ?? 0} tone="amber" hint={inr(s.open_amount)} />
          <Stat label="Won back" value={inr(s.recovered_amount)} tone="green" hint={`${s.by_status.won?.count ?? 0} cases`} />
          <Stat label="Win rate" value={s.win_rate === null ? "-" : pct(s.win_rate, 0)} tone="indigo" hint="of resolved cases" />
        </div>
      )}

      <div className="flex gap-2">
        {["", "open", "submitted", "won", "lost", "accepted"].map((f) => (
          <button key={f} onClick={() => setFilter(f)}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium ${filter === f ? "bg-indigo-600 text-white" : "bg-white text-slate-600 ring-1 ring-slate-200"}`}>
            {f || "All"}
          </button>
        ))}
      </div>

      <Card>
        {data.items.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">
            No disputes yet. Simulate payments on the Overview page first, then press “Simulate 15 disputes”.
          </p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2">Case</th><th className="py-2">Payment</th><th className="py-2">Reason</th>
                <th className="py-2 text-right">Amount</th><th className="py-2 pl-4">Status</th><th className="py-2 text-right">Deadline</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((c) => {
                const left = daysLeft(c.due_by);
                return (
                  <tr key={c.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="py-2 font-mono text-xs"><Link to={`/chargebacks/${c.id}`} className="text-indigo-600 hover:underline">{c.id}</Link></td>
                    <td className="py-2 font-mono text-xs"><Link to={`/payments/${c.payment_id}`} className="text-slate-600 hover:underline">{c.payment_id}</Link></td>
                    <td className="py-2">{REASON[c.reason]}</td>
                    <td className="py-2 text-right tabular-nums">{inr(c.amount)}</td>
                    <td className="py-2 pl-4"><span className={`rounded-full px-2 py-0.5 text-xs ring-1 ${CB_STATUS[c.status]}`}>{c.status}</span></td>
                    <td className={`py-2 text-right ${c.status === "open" && left <= 2 ? "font-semibold text-rose-600" : "text-slate-600"}`}>
                      {c.status === "open" ? `${left} days left` : "-"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
