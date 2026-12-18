import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, inr } from "../components/ui.jsx";

// Remember the analyst name in this browser (wrapped in try/catch: storage can be unavailable).
const loadName = () => { try { return localStorage.getItem("analyst") || ""; } catch { return ""; } };
const saveName = (n) => { try { localStorage.setItem("analyst", n); } catch { /* ignore */ } };

export default function ReviewQueue() {
  const [queue, setQueue] = useState(null);
  const [analyst, setAnalyst] = useState(loadName);
  const [notes, setNotes] = useState({});
  const [done, setDone] = useState([]);
  const [revealed, setRevealed] = useState({});
  const [error, setError] = useState(null);

  const load = () => api.reviewQueue().then(setQueue).catch(setError);
  useEffect(() => { load(); }, []);

  const decide = async (p, action) => {
    if (!analyst.trim()) { setError(new Error("Type your analyst name first.")); return; }
    setError(null);
    try {
      const updated = await api.review(p.id, action, analyst.trim(), notes[p.id] || null);
      const correct = p.simulated_is_fraud === null || p.simulated_is_fraud === undefined
        ? null : (action === "block") === (p.simulated_is_fraud === 1);
      setDone([{ id: p.id, action, amount: p.amount, correct }, ...done]);
      setQueue(queue.filter((q) => q.id !== updated.id));
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Review Queue</h1>
          <p className="text-sm text-slate-500">Payments the model was unsure about. Riskiest first.</p>
        </div>
        <label className="text-sm">
          <span className="text-slate-600">Analyst name</span>
          <input value={analyst} onChange={(e) => { setAnalyst(e.target.value); saveName(e.target.value); }}
            placeholder="e.g. yash" className="ml-2 rounded-lg border border-slate-300 px-3 py-1.5" />
        </label>
      </header>

      <ErrorBox error={error} />

      {done.length > 0 && (
        <p className="text-sm text-slate-600">
          Reviewed this session: {done.length} ({done.filter((d) => d.action === "block").length} blocked, {done.filter((d) => d.action === "approve").length} approved)
          {done.some((d) => d.correct !== null) && <> · your accuracy on simulated payments: <b>{done.filter((d) => d.correct).length}/{done.filter((d) => d.correct !== null).length}</b></>}
        </p>
      )}

      {!queue ? <Loading /> : queue.length === 0 ? (
        <Card><p className="py-10 text-center text-sm text-slate-500">Queue is empty. Simulate payments on the Overview page to fill it.</p></Card>
      ) : (
        <div className="space-y-3">
          {queue.map((p) => (
            <Card key={p.id}>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-64 flex-1">
                  <div className="flex items-center gap-3">
                    <Link to={`/payments/${p.id}`} className="font-mono text-sm text-indigo-600 hover:underline">{p.id}</Link>
                    <span className="text-lg font-semibold">{inr(p.amount)}</span>
                    <span className="text-sm text-slate-500">{p.payment_method.replace("_", " ")} · risk {p.risk_score.toFixed(3)}</span>
                  </div>
                  <ul className="mt-2 flex flex-wrap gap-2">
                    {p.top_reasons.map((r) => (
                      <li key={r.feature} className={`rounded-full px-2.5 py-0.5 text-xs ${
                        r.effect === "raises risk" ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"}`}>
                        {r.description}
                      </li>
                    ))}
                    {p.rules_fired.map((r) => (
                      <li key={r.id} className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs text-amber-800">Rule {r.id}: {r.name}</li>
                    ))}
                  </ul>
                </div>
                <div className="flex items-center gap-2">
                  {p.simulated_is_fraud !== null && p.simulated_is_fraud !== undefined && (
                    revealed[p.id]
                      ? <span className={`rounded px-2 py-1 text-xs font-semibold ${p.simulated_is_fraud ? "bg-rose-100 text-rose-700" : "bg-emerald-100 text-emerald-700"}`}>
                          {p.simulated_is_fraud ? "Really fraud" : "Really honest"}</span>
                      : <button onClick={() => setRevealed({ ...revealed, [p.id]: true })}
                          className="text-xs text-slate-500 underline" title="Training mode: simulated payments know the answer">Reveal answer</button>
                  )}
                  <input placeholder="Note (optional)" value={notes[p.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [p.id]: e.target.value })}
                    className="w-48 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
                  <button onClick={() => decide(p, "approve")}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700">Approve</button>
                  <button onClick={() => decide(p, "block")}
                    className="rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-rose-700">Block</button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
