import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, Stat, inr, pct } from "../components/ui.jsx";

const KIND_STYLE = {
  device: { fill: "#64748b", label: "Device" },
  card: { fill: "#8b5cf6", label: "Card" },
  email: { fill: "#0ea5e9", label: "Email" },
};
const riskColor = (risk, review, block) => (risk >= block ? "#e11d48" : risk >= review ? "#c27c0e" : "#2f8257");

export default function AbuseRings() {
  const [data, setData] = useState(null);
  const [model, setModel] = useState(null);
  const [selected, setSelected] = useState(null);
  const [graph, setGraph] = useState(null);
  const [hover, setHover] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([api.rings(), api.model()])
      .then(([r, m]) => { setData(r); setModel(m); if (r.clusters.length) setSelected(r.clusters[0].cluster_id); })
      .catch(setError);
  }, []);

  useEffect(() => {
    if (!selected) return;
    setGraph(null);
    api.ringGraph(selected).then(setGraph).catch(setError);
  }, [selected]);

  if (error) return <ErrorBox error={error} />;
  if (!data || !model) return <Loading />;
  const s = data.summary;
  const { review, block } = model.thresholds;
  const current = data.clusters.find((c) => c.cluster_id === selected);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Abuse Rings</h1>
        <p className="text-sm text-slate-500">
          Payments linked through shared devices, cards and emails. Many fake accounts behind one fraudster show up as one cluster.
        </p>
      </header>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Clusters (3+ customers)" value={s.clusters_found} hint={`from ${data.payments.toLocaleString("en-IN")} payments`} />
        <Stat label="Likely fraud rings" value={s.likely_rings} tone="red" hint={`${s.payments_in_rings} payments`} />
        <Stat label="Money in rings" value={inr(s.amount_in_rings)} tone="amber" />
        <Stat label="Fraud the model missed, caught by rings" value={s.fraud_missed_by_model_but_in_rings} tone="green"
          hint="scored below the review threshold" />
      </div>

      <div className="grid gap-6 xl:grid-cols-5">
        <Card title="Clusters" className="xl:col-span-2">
          <div className="max-h-[520px] overflow-y-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-2">Cluster</th><th className="py-2 text-right">Accounts</th>
                  <th className="py-2 text-right">Avg risk</th><th className="py-2 pl-4">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {data.clusters.map((c) => (
                  <tr key={c.cluster_id} onClick={() => setSelected(c.cluster_id)}
                    className={`cursor-pointer border-b border-slate-100 ${c.cluster_id === selected ? "bg-brand-50" : "hover:bg-slate-50"}`}>
                    <td className="py-2 font-mono text-xs">{c.cluster_id}</td>
                    <td className="py-2 text-right">{c.customers}</td>
                    <td className="py-2 text-right tabular-nums">{c.avg_risk.toFixed(3)}</td>
                    <td className="py-2 pl-4">
                      <span className={`rounded-full px-2 py-0.5 text-xs ${c.verdict.startsWith("likely")
                        ? "bg-rose-50 text-rose-700" : "bg-slate-100 text-slate-600"}`}>
                        {c.verdict.startsWith("likely") ? "ring" : "benign"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title={current ? `${current.cluster_id}: ${current.verdict}` : "Cluster"} className="xl:col-span-3">
          {current && (
            <div className="mb-3 grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
              <p><span className="text-slate-500">Accounts</span> <b>{current.customers}</b></p>
              <p><span className="text-slate-500">Payments</span> <b>{current.payments}</b></p>
              <p><span className="text-slate-500">Amount</span> <b>{inr(current.amount)}</b></p>
              <p><span className="text-slate-500">Shared devices</span> <b>{current.shared_devices}</b></p>
              <p><span className="text-slate-500">Shared cards</span> <b>{current.shared_cards}</b></p>
              <p><span className="text-slate-500">Shared emails</span> <b>{current.shared_emails}</b></p>
              <p><span className="text-slate-500">High-risk payments</span> <b>{pct(current.high_risk_share, 0)}</b></p>
              <p><span className="text-slate-500">Missed by model</span> <b>{current.fraud_missed_by_model}</b></p>
            </div>
          )}
          {!graph ? <Loading /> : <RingGraph graph={graph} review={review} block={block} onHover={setHover} />}
          <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-slate-600">
            <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-emerald-500" />payment (low risk)</span>
            <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-amber-500" />payment (review)</span>
            <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-full bg-rose-600" />payment (block)</span>
            {Object.entries(KIND_STYLE).map(([k, v]) => (
              <span key={k} className="flex items-center gap-1"><span className="h-3 w-3 rotate-45" style={{ background: v.fill }} />{v.label}</span>
            ))}
          </div>
          <p className="mt-2 h-5 text-xs text-slate-700">{hover}</p>
        </Card>
      </div>

      <PaymentNeighbourhood review={review} block={block} />
    </div>
  );
}

function RingGraph({ graph, review, block, onHover }) {
  const W = 640, H = 420, pad = 30;
  const xs = graph.nodes.map((n) => n.x), ys = graph.nodes.map((n) => n.y);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const sx = (x) => pad + ((x - minX) / (maxX - minX || 1)) * (W - 2 * pad);
  const sy = (y) => pad + ((y - minY) / (maxY - minY || 1)) * (H - 2 * pad);
  const byId = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full rounded-lg bg-slate-50">
      {graph.edges.map((e, i) => (
        <line key={i} x1={sx(byId[e.source].x)} y1={sy(byId[e.source].y)} x2={sx(byId[e.target].x)} y2={sy(byId[e.target].y)}
          stroke="#cbd5e1" strokeWidth="1" />
      ))}
      {graph.nodes.map((n) => {
        const x = sx(n.x), y = sy(n.y);
        const text = n.kind === "payment"
          ? `${n.label} · ${n.customer} · ₹${Math.round(n.amount).toLocaleString("en-IN")} · risk ${n.risk.toFixed(3)}`
          : `${KIND_STYLE[n.kind].label}: ${n.label}`;
        return n.kind === "payment" ? (
          <circle key={n.id} cx={x} cy={y} r={n.is_start ? 10 : 6} fill={riskColor(n.risk, review, block)} stroke={n.is_start ? "#0f172a" : "white"} strokeWidth={n.is_start ? 3 : 1.5}
            onMouseEnter={() => onHover(text)} onMouseLeave={() => onHover(null)} />
        ) : (
          <rect key={n.id} x={x - 7} y={y - 7} width="14" height="14" transform={`rotate(45 ${x} ${y})`}
            fill={KIND_STYLE[n.kind].fill} stroke="white" strokeWidth="1.5"
            onMouseEnter={() => onHover(text)} onMouseLeave={() => onHover(null)} />
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// Look up ONE payment and see everything linked to it
// ---------------------------------------------------------------------------
function PaymentNeighbourhood({ review, block }) {
  const [examples, setExamples] = useState([]);
  const [query, setQuery] = useState("");
  const [hops, setHops] = useState(2);
  const [result, setResult] = useState(null);
  const [hover, setHover] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.neighbourhoodExamples().then(setExamples).catch(setError); }, []);

  const lookup = async (id = query, h = hops) => {
    if (!id.trim()) return;
    setQuery(id); setBusy(true); setError(null);
    try { setResult(await api.neighbourhood(id.trim(), h)); } catch (e) { setError(e); setResult(null); } finally { setBusy(false); }
  };

  const s = result?.summary;
  return (
    <Card title="Payment neighbourhood">
      <p className="mb-3 text-sm text-slate-600">
        Pick one payment and see its device, card and email, and every other payment that shares them. A payment can look safe on its own
        and still sit next to a ring.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && lookup()}
          placeholder="Payment ID, e.g. pay_7_052376" className="w-72 rounded-lg border border-slate-300 px-3 py-1.5 font-mono text-sm" />
        <select value={hops} onChange={(e) => { setHops(Number(e.target.value)); if (result) lookup(query, Number(e.target.value)); }}
          className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
          <option value={1}>Direct links only</option>
          <option value={2}>Up to 2 steps away</option>
          <option value={3}>Up to 3 steps away</option>
        </select>
        <button onClick={() => lookup()} disabled={busy}
          className="rounded-lg bg-brand-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-50">
          {busy ? "Looking…" : "Show links"}
        </button>
        {examples.map((e) => (
          <button key={e.payment_id} onClick={() => lookup(e.payment_id)}
            className="rounded-lg bg-white px-3 py-1.5 text-xs text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">{e.label}</button>
        ))}
      </div>
      <div className="mt-3"><ErrorBox error={error} /></div>

      {result && (
        <div className="mt-4 grid gap-6 xl:grid-cols-5">
          <div className="space-y-4 xl:col-span-2">
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              <p className="font-mono text-xs text-slate-500">{result.payment.id}</p>
              <p className="mt-1">
                {result.payment.customer} · {inr(result.payment.amount)} · own risk <b>{result.payment.risk.toFixed(3)}</b>
                {result.payment.is_fraud === 1 && <span className="ml-2 rounded-full bg-rose-50 px-2 py-0.5 text-xs text-rose-700">actually fraud</span>}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Stat label="Linked payments" value={s.linked_payments} hint={inr(s.linked_amount)} />
              <Stat label="Other accounts" value={s.other_customers} tone={s.other_customers >= 3 ? "red" : "slate"} />
              <Stat label="Linked high-risk" value={s.linked_high_risk} tone={s.linked_high_risk > 0 ? "red" : "green"}
                hint={s.max_linked_risk != null ? `max risk ${s.max_linked_risk.toFixed(3)}` : "nothing linked"} />
              <Stat label="Shared identities" value={s.shared_identities} hint="used by 2+ accounts" />
            </div>
            {result.cluster ? (
              <p className={`rounded-lg px-3 py-2 text-sm ring-1 ${result.cluster.verdict.startsWith("likely")
                ? "bg-rose-50 text-rose-800 ring-rose-200" : "bg-slate-50 text-slate-700 ring-slate-200"}`}>
                Part of <span className="font-mono">{result.cluster.cluster_id}</span> ({result.cluster.customers} accounts): <b>{result.cluster.verdict}</b>
              </p>
            ) : <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 ring-1 ring-emerald-200">Not part of any cluster of 3+ accounts.</p>}
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-1">Identity</th><th>Accounts</th><th>Payments</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {result.identities.slice(0, 8).map((i) => (
                  <tr key={i.kind + i.label}>
                    <td className="py-1"><span className="text-slate-500">{KIND_STYLE[i.kind].label}</span> <span className="font-mono text-xs">{i.label}</span></td>
                    <td className={i.customers > 1 ? "font-semibold text-rose-600" : ""}>{i.customers}</td>
                    <td>{i.payments}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="xl:col-span-3">
            <RingGraph graph={result} review={review} block={block} onHover={setHover} />
            <p className="mt-2 h-5 text-xs text-slate-700">{hover || "The large outlined dot is the payment you looked up. Hover any node for details."}</p>
          </div>
        </div>
      )}
    </Card>
  );
}
