import { useEffect, useState } from "react";
import { CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, Stat, inr, pct } from "../components/ui.jsx";

const fmtTime = (iso, hours) =>
  new Date(iso).toLocaleString("en-IN", hours >= 24
    ? { day: "numeric", month: "short" }
    : { day: "numeric", month: "short", hour: "2-digit" });

export default function FraudPulse() {
  const [windowHours, setWindowHours] = useState(24);
  const [z, setZ] = useState(3);
  const [attack, setAttack] = useState(true);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const runReplay = () => {
    setBusy(true);
    setError(null);
    api.pulseReplay({ window_hours: windowHours, z_threshold: z, inject_attack: attack })
      .then(setData).catch(setError).finally(() => setBusy(false));
  };

  useEffect(runReplay, [windowHours, z, attack]);

  const upload = async (file) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setData(await api.pulseUpload(await file.text(), windowHours, z));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const downloadSample = async () => {
    const { csv } = await api.pulseSample();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    link.download = "payshield_sample_payments.csv";
    link.click();
  };

  const chart = data?.windows.map((w) => ({
    time: fmtTime(w.start, data.window_hours),
    "Flagged rate": w.flagged_rate * 100,
    "Usual rate": w.baseline === null ? null : w.baseline * 100,
    "Actual fraud rate": w.fraud_rate === undefined ? null : w.fraud_rate * 100,
    alert: w.alert ? w.flagged_rate * 100 : null,
  }));

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Fraud Pulse</h1>
        <p className="text-sm text-slate-500">
          Payments grouped into time windows. An alert fires when the share of risky payments jumps far above its usual level.
        </p>
      </header>

      <Card>
        <div className="flex flex-wrap items-end gap-6 text-sm">
          <label>
            <span className="block text-slate-600">Window size</span>
            <select value={windowHours} onChange={(e) => setWindowHours(Number(e.target.value))}
              className="mt-1 rounded-lg border border-slate-300 px-3 py-1.5">
              {[6, 12, 24, 48].map((h) => <option key={h} value={h}>{h} hours</option>)}
            </select>
          </label>
          <label className="w-56">
            <span className="flex justify-between text-slate-600"><span>Alert sensitivity (z ≥)</span><b>{z}</b></span>
            <input type="range" min={2} max={6} step={0.5} value={z} onChange={(e) => setZ(Number(e.target.value))}
              className="mt-2 w-full accent-indigo-600" />
          </label>
          <label className="flex items-center gap-2 text-slate-700">
            <input type="checkbox" checked={attack} onChange={(e) => setAttack(e.target.checked)} />
            Inject a card-testing attack
          </label>
          <button onClick={runReplay} className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700">
            Replay test period
          </button>
          <div className="ml-auto flex items-center gap-3">
            <button onClick={downloadSample} className="text-indigo-600 hover:underline">Sample CSV</button>
            <label className="cursor-pointer rounded-lg px-4 py-2 font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50">
              Upload CSV
              <input type="file" accept=".csv" className="hidden" onChange={(e) => upload(e.target.files[0])} />
            </label>
          </div>
        </div>
      </Card>

      <ErrorBox error={error} />
      {busy && !data && <Loading />}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Source" value={data.source.includes("CSV") ? "CSV" : "Replay"} hint={data.source} />
            <Stat label="Payments" value={data.payments.toLocaleString("en-IN")} hint={`${data.windows.length} windows of ${data.window_hours}h`} />
            <Stat label="Alerts" value={data.alerts.length} tone={data.alerts.length ? "red" : "green"} />
            <Stat label="Flagged if score ≥" value={data.review_threshold} tone="indigo" hint="the review threshold" />
          </div>

          <Card title="Flagged rate per window">
            <ResponsiveContainer width="100%" height={320}>
              <ComposedChart data={chart}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} minTickGap={24} />
                <YAxis unit="%" tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => (v === null ? "-" : `${Number(v).toFixed(1)}%`)} />
                <Legend />
                <Line type="monotone" dataKey="Flagged rate" stroke="#6366f1" dot={false} strokeWidth={2} />
                <Line type="monotone" dataKey="Usual rate" stroke="#94a3b8" dot={false} strokeDasharray="5 4" />
                {data.has_labels && <Line type="monotone" dataKey="Actual fraud rate" stroke="#f43f5e" dot={false} strokeWidth={1} />}
                <Scatter dataKey="alert" name="Alert" fill="#e11d48" />
              </ComposedChart>
            </ResponsiveContainer>
          </Card>

          <Card title={`Alerts (${data.alerts.length})`}>
            {data.alerts.length === 0 ? (
              <p className="text-sm text-slate-500">No unusual windows. Try injecting an attack or lowering the sensitivity.</p>
            ) : (
              <ul className="space-y-2">
                {data.alerts.map((a) => (
                  <li key={a.start} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
                    <span><b>{fmtTime(a.start, data.window_hours)}</b>: {a.message}</span>
                    <span className="font-mono">{pct(a.flagged_rate)} vs {pct(a.baseline)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
