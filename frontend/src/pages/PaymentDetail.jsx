import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { Card, DecisionBadge, ErrorBox, Loading, RiskBar, StatusBadge, inr } from "../components/ui.jsx";

export default function PaymentDetail() {
  const { id } = useParams();
  const [p, setP] = useState(null);
  const [model, setModel] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    Promise.all([api.payment(id), api.model()])
      .then(([payment, m]) => { setP(payment); setModel(m); })
      .catch(setError);
  }, [id]);

  if (error) return <ErrorBox error={error} />;
  if (!p || !model) return <Loading />;

  const { review, block } = model.thresholds;

  return (
    <div className="space-y-6">
      <Link to="/payments" className="text-sm text-indigo-600 hover:underline">← All payments</Link>

      <header className="flex flex-wrap items-center gap-3">
        <h1 className="font-mono text-xl font-semibold text-slate-900">{p.id}</h1>
        <DecisionBadge decision={p.decision} />
        <StatusBadge status={p.status} />
      </header>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Payment" className="lg:col-span-1">
          <dl className="space-y-2 text-sm">
            <Row k="Amount" v={inr(p.amount)} />
            <Row k="Customer" v={p.customer_id} />
            <Row k="Method" v={p.payment_method.replace("_", " ")} />
            <Row k="Created" v={new Date(p.created_at).toLocaleString("en-IN")} />
          </dl>
        </Card>

        <Card title="Fraud decision" className="lg:col-span-2">
          <div className="flex items-baseline justify-between">
            <p className="text-3xl font-semibold tabular-nums">{p.risk_score.toFixed(3)}</p>
            <p className="text-xs text-slate-500">Review from {review} · Block from {block}</p>
          </div>
          <div className="mt-3"><RiskBar score={p.risk_score} review={review} block={block} /></div>
          <p className="mt-3 text-sm text-slate-600">
            Model said <b>{p.model_decision}</b>
            {p.decision !== p.model_decision && <> → merchant rules escalated it to <b>{p.decision}</b></>}.
          </p>

          <h3 className="mt-5 text-xs font-semibold uppercase tracking-wide text-slate-500">Why (top 3 reasons)</h3>
          <ul className="mt-2 space-y-2">
            {p.top_reasons.map((r) => (
              <li key={r.feature} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-sm">
                <span>{r.description}</span>
                <span className={r.effect === "raises risk" ? "text-rose-600" : "text-emerald-600"}>
                  {r.effect === "raises risk" ? "▲" : "▼"} {r.effect}
                </span>
              </li>
            ))}
          </ul>

          {p.rules_fired.length > 0 && (
            <>
              <h3 className="mt-5 text-xs font-semibold uppercase tracking-wide text-slate-500">Merchant rules fired</h3>
              <ul className="mt-2 space-y-1 text-sm">
                {p.rules_fired.map((r) => (
                  <li key={r.id}><b>{r.id}</b> {r.name} → <DecisionBadge decision={r.action} /> <span className="text-slate-500">{r.reason}</span></li>
                ))}
              </ul>
            </>
          )}
        </Card>
      </div>

      {p.review_outcome && (
        <Card title="Analyst review">
          <p className="text-sm">
            <b>{p.reviewed_by}</b> chose <b>{p.review_outcome}</b> on {new Date(p.reviewed_at).toLocaleString("en-IN")}
            {p.review_note && <> — “{p.review_note}”</>}
          </p>
        </Card>
      )}

      <Card title="Everything the model saw">
        <dl className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(p.features).map(([k, v]) => <Row key={k} k={k.replaceAll("_", " ")} v={String(v)} />)}
        </dl>
      </Card>
    </div>
  );
}

function Row({ k, v }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 pb-1">
      <dt className="text-slate-500">{k}</dt>
      <dd className="font-medium text-slate-800">{v}</dd>
    </div>
  );
}
