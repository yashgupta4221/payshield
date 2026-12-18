import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "../api.js";
import { Card, DecisionBadge, ErrorBox, RiskBar } from "../components/ui.jsx";
import BatchScore from "../components/BatchScore.jsx";

// Ready-made examples of each fraud pattern the model learned, plus a normal payment.
const PRESETS = {
  "Normal UPI payment": { amount: 900, hour: 14, account_age_days: 800, txn_count_24h: 1, distinct_cards_24h: 1, failed_attempts_24h: 0, prior_chargebacks: 0, is_new_device: 0, ip_country_mismatch: 0, billing_shipping_mismatch: 0, email_domain_risk: "low", payment_method: "upi" },
  "Card testing": { amount: 250, hour: 3, account_age_days: 120, txn_count_24h: 6, distinct_cards_24h: 4, failed_attempts_24h: 4, prior_chargebacks: 0, is_new_device: 1, ip_country_mismatch: 0, billing_shipping_mismatch: 0, email_domain_risk: "medium", payment_method: "credit_card" },
  "Account takeover": { amount: 12500, hour: 2, account_age_days: 900, txn_count_24h: 1, distinct_cards_24h: 1, failed_attempts_24h: 1, prior_chargebacks: 0, is_new_device: 1, ip_country_mismatch: 1, billing_shipping_mismatch: 1, email_domain_risk: "low", payment_method: "credit_card" },
  "Fake new account": { amount: 6000, hour: 16, account_age_days: 2, txn_count_24h: 2, distinct_cards_24h: 1, failed_attempts_24h: 0, prior_chargebacks: 0, is_new_device: 1, ip_country_mismatch: 0, billing_shipping_mismatch: 1, email_domain_risk: "high", payment_method: "wallet" },
};

const NUMBER_FIELDS = [
  ["amount", "Amount (₹)"], ["hour", "Hour (0-23)"], ["account_age_days", "Account age (days)"],
  ["txn_count_24h", "Payments in 24h"], ["distinct_cards_24h", "Cards in 24h"],
  ["failed_attempts_24h", "Failed attempts 24h"], ["prior_chargebacks", "Past chargebacks"],
];
const FLAGS = [
  ["is_new_device", "New device"], ["ip_country_mismatch", "Foreign IP"], ["billing_shipping_mismatch", "Billing ≠ shipping"],
];

export default function RiskCheck() {
  const location = useLocation();
  const loaded = location.state?.payment;
  const [form, setForm] = useState(loaded ?? PRESETS["Normal UPI payment"]);
  const [result, setResult] = useState(null);
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState(null);

  const set = (key, value) => setForm({ ...form, [key]: value });

  const run = async (save) => {
    setError(null);
    setSaved(null);
    try {
      if (save) {
        const payment = await api.createPayment({ ...form, customer_id: "cust_manual" });
        setSaved(payment);
        setResult(payment);
      } else {
        setResult(await api.score(form));
      }
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Risk Check</h1>
        <p className="text-sm text-slate-500">Try any payment and see what PayShield decides, and why.</p>
      </header>
      {loaded && <p className="rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-800 ring-1 ring-brand-200">Loaded from Model Evidence: {location.state.from}</p>}

      <div className="flex flex-wrap gap-2">
        {Object.keys(PRESETS).map((name) => (
          <button key={name} onClick={() => { setForm(PRESETS[name]); setResult(null); setSaved(null); }}
            className="rounded-lg bg-white px-3 py-1.5 text-sm text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
            {name}
          </button>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Payment details">
          <div className="grid grid-cols-2 gap-3">
            {NUMBER_FIELDS.map(([key, label]) => (
              <label key={key} className="text-sm">
                <span className="text-slate-600">{label}</span>
                <input type="number" value={form[key]} onChange={(e) => set(key, Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5" />
              </label>
            ))}
            <label className="text-sm">
              <span className="text-slate-600">Email domain risk</span>
              <select value={form.email_domain_risk} onChange={(e) => set("email_domain_risk", e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5">
                {["low", "medium", "high"].map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
            <label className="text-sm">
              <span className="text-slate-600">Payment method</span>
              <select value={form.payment_method} onChange={(e) => set("payment_method", e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5">
                {["upi", "credit_card", "debit_card", "net_banking", "wallet"].map((v) => <option key={v}>{v}</option>)}
              </select>
            </label>
          </div>
          <div className="mt-4 flex flex-wrap gap-4">
            {FLAGS.map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={form[key] === 1} onChange={(e) => set(key, e.target.checked ? 1 : 0)} />
                {label}
              </label>
            ))}
          </div>
          <div className="mt-5 flex gap-2">
            <button onClick={() => run(false)} className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800">
              Check risk
            </button>
            <button onClick={() => run(true)} className="rounded-lg px-4 py-2 text-sm font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">
              Check and save as payment
            </button>
          </div>
          <div className="mt-3"><ErrorBox error={error} /></div>
        </Card>

        <Card title="Decision">
          {!result ? (
            <p className="py-10 text-center text-sm text-slate-500">Pick an example or edit the fields, then press “Check risk”.</p>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <p className="text-4xl font-semibold tabular-nums">{result.risk_score.toFixed(3)}</p>
                <div className="scale-125"><DecisionBadge decision={result.decision} /></div>
              </div>
              {result.thresholds && (
                <RiskBar score={result.risk_score} review={result.thresholds.review} block={result.thresholds.block} />
              )}
              <p className="text-sm text-slate-600">
                Model said <b>{result.model_decision}</b>
                {result.decision !== result.model_decision && <> → merchant rules made it <b>{result.decision}</b></>}.
              </p>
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
              {result.rules_fired.map((r) => (
                <p key={r.id} className="text-sm"><b>{r.id}</b> {r.name}: {r.reason}</p>
              ))}
              {saved && (
                <p className="text-sm text-emerald-700">
                  Saved as <Link to={`/payments/${saved.id}`} className="font-mono underline">{saved.id}</Link>
                  {saved.status === "in_review" && <> and added to the <Link to="/review-queue" className="underline">review queue</Link></>}.
                </p>
              )}
            </div>
          )}
        </Card>
      </div>

      <BatchScore />
    </div>
  );
}
