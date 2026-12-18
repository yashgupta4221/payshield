import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, Stat, inr, pct } from "../components/ui.jsx";

const TABS = [
  ["overview", "Pipeline"], ["data", "Data check & EDA"], ["split", "Time split"],
  ["experiments", "Experiments"], ["final", "Held-out test"], ["failures", "What didn't work"],
];

export default function RealData() {
  const [tab, setTab] = useState("overview");
  const [status, setStatus] = useState(null);
  const [reports, setReports] = useState({});
  const [error, setError] = useState(null);

  useEffect(() => {
    api.ieeeStatus().then(setStatus).catch(setError);
    for (const name of ["data-check", "eda", "split", "experiments", "selected", "final", "failure-analysis"]) {
      api.ieeeReport(name).then((r) => setReports((all) => ({ ...all, [name]: r }))).catch(() => {});
    }
  }, []);

  if (error) return <ErrorBox error={error} />;
  if (!status) return <Loading />;

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold text-slate-900">Real Data · IEEE-CIS</h1>
        <p className="text-sm text-slate-500">
          The same fraud approach proven on ~590,000 real, anonymised e-commerce transactions (Vesta / IEEE-CIS, Kaggle).
          Everything is chosen on VALIDATION; the newest 15% is opened exactly once.
        </p>
      </header>

      <div className="flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map(([key, label]) => (
          <button key={key} onClick={() => setTab(key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === key ? "border-brand-700 font-medium text-brand-800" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
            {label}
          </button>
        ))}
      </div>

      {tab === "overview" && <Overview status={status} selected={reports.selected} final={reports.final} />}
      {tab === "data" && <DataTab check={reports["data-check"]} eda={reports.eda} />}
      {tab === "split" && <SplitTab split={reports.split} />}
      {tab === "experiments" && <ExperimentsTab experiments={reports.experiments} selected={reports.selected} />}
      {tab === "final" && <FinalTab final={reports.final} record={status.held_out_record} selected={reports.selected} />}
      {tab === "failures" && <FailuresTab analysis={reports["failure-analysis"]} />}
    </div>
  );
}

const Missing = ({ command }) => (
  <Card><p className="py-8 text-center text-sm text-slate-500">Not created yet. Run <code className="rounded bg-slate-100 px-1.5 py-0.5">{command}</code> in the terminal.</p></Card>
);

function Overview({ status, selected, final }) {
  return (
    <div className="space-y-6">
      {final && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Held-out PR-AUC" value={final.pr_auc} tone="indigo" hint={`fraud base rate ${pct(final.fraud_rate, 2)}`} />
          <Stat label="Precision at block" value={pct(final.precision_at_block)} tone="green" hint={`~${final.lift_over_base_rate}× the base rate`} />
          <Stat label="Fraud caught (review or block)" value={pct(final.recall_review_or_block, 0)} hint={`block alone ${pct(final.recall_at_block, 0)}`} />
          <Stat label="Cost vs approving everything" value={inr(final.cost.total_cost)} tone="green"
            hint={`instead of ${inr(final.cost_approve_all.total_cost)} (${pct(1 - final.cost.total_cost / final.cost_approve_all.total_cost, 0)} lower)`} />
        </div>
      )}
      <Card title="Pipeline">
        <ol className="space-y-2">
          {status.steps.map((s, i) => (
            <li key={s.step} className="flex items-center gap-3 text-sm">
              <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold ${s.done ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>
                {s.done ? "✓" : i + 1}
              </span>
              <span className={s.done ? "text-slate-800" : "text-slate-500"}>{s.step}</span>
              {!s.done && <code className="ml-auto rounded bg-slate-100 px-1.5 py-0.5 text-xs">{s.command}</code>}
            </li>
          ))}
        </ol>
      </Card>
      {selected && (
        <Card title="Selected model (frozen on validation)">
          <p className="text-sm text-slate-700">
            <b>{selected.experiment_id}</b> · {selected.model.replace("_", " ")} · feature set <code>{selected.feature_set}</code> ({selected.numeric.length + selected.categorical.length} columns)
            {selected.thresholds && <> · review ≥ {selected.thresholds.review}, block ≥ {selected.thresholds.block}</>}
          </p>
          <p className="mt-1 font-mono text-xs text-slate-400">sha256 {selected.model_sha256}</p>
        </Card>
      )}
      <p className="text-xs text-slate-500">
        Why are the live pages (Risk Check, Rings, Pulse…) still on synthetic data? They need readable fields such as device links and account age,
        which IEEE-CIS masks. This page proves the modelling approach on real data; the product pages demonstrate the workflow.
      </p>
      <Link to="/transactions" className="inline-block text-sm font-medium text-brand-700 hover:underline">Browse the real validation transactions →</Link>
    </div>
  );
}

function DataTab({ check, eda }) {
  if (!check) return <Missing command="make ieee-check" />;
  return (
    <div className="space-y-6">
      <Card title={`Data check · ${check.passed ? "all passed" : "FAILED"}`}>
        <ul className="divide-y divide-slate-100 text-sm">
          {check.checks.map((c) => (
            <li key={c.check} className="flex gap-3 py-2">
              <span className={c.passed ? "text-emerald-600" : "text-rose-600"}>{c.passed ? "✓" : "✗"}</span>
              <span className="w-80 text-slate-700">{c.check}</span>
              <span className="text-slate-500">{c.detail}</span>
            </li>
          ))}
        </ul>
      </Card>
      {!eda ? <Missing command="make ieee-eda" /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Training transactions" value={eda.rows.toLocaleString("en-IN")} hint={`${eda.days} days`} />
            <Stat label="Fraud rate" value={pct(eda.fraud_rate, 2)} tone="red" hint={`${eda.fraud.toLocaleString("en-IN")} frauds`} />
            <Stat label="Median amount · fraud vs legit" value={`$${eda.amount.fraud.median} / $${eda.amount.legit.median}`} />
            <Stat label="Have identity data" value={pct(eda.identity_available_rate, 0)} hint="device / browser info" />
          </div>
          <Card title="Fraud rate by week (train split)">
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={eda.fraud_rate_by_week}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="week" tick={{ fontSize: 12 }} />
                <YAxis tickFormatter={(v) => pct(v, 1)} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => pct(v, 2)} labelFormatter={(w) => `Week ${w}`} />
                <Line dataKey="fraud_rate" stroke="#1d6b45" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </Card>
          <div className="grid gap-6 lg:grid-cols-2">
            {Object.entries(eda.by_category).map(([col, rows]) => (
              <Card key={col} title={`Fraud rate by ${col}`}>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart data={rows} layout="vertical" margin={{ left: 40 }}>
                    <XAxis type="number" tickFormatter={(v) => pct(v, 0)} tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="value" tick={{ fontSize: 11 }} width={110} />
                    <Tooltip formatter={(v) => pct(v, 2)} />
                    <Bar dataKey="fraud_rate" fill="#b4233c" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Card>
            ))}
          </div>
          <Card title="Missing values (share of rows)">
            <div className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm sm:grid-cols-3">
              {eda.missing_share.map((m) => (
                <p key={m.column} className="flex justify-between"><span className="font-mono text-xs">{m.column}</span><span className="tabular-nums">{pct(m.missing, 0)}</span></p>
              ))}
            </div>
          </Card>
          <ul className="list-disc pl-5 text-sm text-slate-600">{eda.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </>
      )}
    </div>
  );
}

function SplitTab({ split }) {
  if (!split) return <Missing command="make ieee-eda" />;
  return (
    <Card title="Chronological 70 / 15 / 15 split">
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr><th className="py-2">Split</th><th>Rows</th><th>Fraud</th><th>Fraud rate</th><th>Days</th><th>Median amount</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {split.splits.map((s) => (
            <tr key={s.split}>
              <td className="py-2 font-medium">{s.split}</td><td>{s.rows.toLocaleString("en-IN")}</td><td>{s.fraud.toLocaleString("en-IN")}</td>
              <td>{pct(s.fraud_rate, 2)}</td><td>{s.first_day} – {s.last_day}</td><td>${s.median_amount}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-sm text-slate-600">{split.rule}.</p>
      <p className="text-sm text-slate-500">Why: {split.why}.</p>
    </Card>
  );
}

function ExperimentsTab({ experiments, selected }) {
  if (!experiments) return <Missing command="make ieee-experiments" />;
  const rows = [...experiments.experiments].sort((a, b) => b.pr_auc - a.pr_auc);
  return (
    <Card title={`Experiment log · ${rows.length} runs, judged on validation`}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
            <tr><th className="py-2">Experiment</th><th>Model</th><th>Features</th><th>Class weight</th><th>PR-AUC</th><th>ROC-AUC</th>
              <th>Prec / rec @0.5</th><th>Top 1% precision</th><th>Time</th><th>Converged</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((e) => (
              <tr key={e.experiment_id} className={selected?.experiment_id === e.experiment_id ? "bg-brand-50" : ""}>
                <td className="py-2 font-mono text-xs">{e.experiment_id}{selected?.experiment_id === e.experiment_id && <span className="ml-2 rounded bg-brand-700 px-1.5 py-0.5 font-sans text-[10px] text-white">SELECTED</span>}</td>
                <td>{e.model.replace("_", " ")}</td><td>{e.feature_set} ({e.features})</td><td>{e.class_weight}</td>
                <td className="font-semibold tabular-nums">{e.pr_auc}</td><td className="tabular-nums">{e.roc_auc}</td>
                <td className="tabular-nums">{e.precision_at_0_5} / {e.recall_at_0_5}</td><td className="tabular-nums">{e.precision_top_1pct}</td>
                <td className="tabular-nums">{e.train_seconds}s</td>
                <td>{e.converged ? <span className="text-emerald-700">yes</span> : <span className="font-semibold text-rose-600">no</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-slate-500">Random guessing would score PR-AUC ≈ the fraud rate ({pct(rows[0]?.fraud_rate, 1)}). Unconverged runs are never selected.</p>
    </Card>
  );
}

function FinalTab({ final, record, selected }) {
  if (!final) {
    return (
      <Card title="Held-out test: not opened yet">
        <p className="text-sm text-slate-600">
          The newest 15% of transactions is sealed. Run <code className="rounded bg-slate-100 px-1.5 py-0.5">make ieee-evaluate</code> only when the model and
          thresholds are final{selected?.thresholds ? ` (currently ${selected.experiment_id}, review ≥ ${selected.thresholds.review}, block ≥ ${selected.thresholds.block})` : ""}.
          It can run once; a second attempt is refused.
        </p>
      </Card>
    );
  }
  const v = final.validation_same_thresholds;
  const curve = final.curve.map((p, i) => ({ recall: p.recall, test: p.precision, validation: v.curve[i]?.precision }));
  const rows = [["PR-AUC", "pr_auc"], ["Precision at block", "precision_at_block"], ["Recall at block", "recall_at_block"],
    ["Fraud caught (review or block)", "recall_review_or_block"], ["Fraud value captured at block", "fraud_value_capture_at_block"],
    ["Share of traffic blocked", "share_blocked"], ["F1 at block", "f1_at_block"]];
  return (
    <div className="space-y-6">
      <Card title="Validation vs held-out test (same frozen model and thresholds)">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-2">Metric</th><th>Validation</th><th>Test</th><th>Change</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map(([label, key]) => {
              const d = final[key] - v[key];
              return (
                <tr key={key}><td className="py-2">{label}</td><td className="tabular-nums">{v[key]}</td><td className="font-semibold tabular-nums">{final[key]}</td>
                  <td className={`tabular-nums ${Math.abs(d) < 0.005 ? "text-slate-500" : d < 0 ? "text-rose-600" : "text-emerald-700"}`}>{d >= 0 ? "+" : ""}{d.toFixed(4)}</td></tr>
              );
            })}
            <tr><td className="py-2">False positives / negatives at block</td><td>{v.false_positives_at_block} / {v.false_negatives_at_block}</td>
              <td className="font-semibold">{final.false_positives_at_block} / {final.false_negatives_at_block}</td><td /></tr>
          </tbody>
        </table>
      </Card>
      <Card title="Precision–recall: validation vs test">
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={curve}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" dataKey="recall" domain={[0, 1]} tickFormatter={(x) => pct(x, 0)} tick={{ fontSize: 12 }} />
            <YAxis domain={[0, 1]} tickFormatter={(x) => pct(x, 0)} tick={{ fontSize: 12 }} />
            <Tooltip formatter={(x) => pct(x)} labelFormatter={(x) => `Recall ${pct(x, 0)}`} />
            <Legend verticalAlign="top" />
            <Line dataKey="validation" name="Validation" stroke="#94a3b8" strokeWidth={2} dot={false} />
            <Line dataKey="test" name="Held-out test" stroke="#1d6b45" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </Card>
      {record && (
        <Card title="Held-out test access record">
          <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
            {Object.entries(record).map(([k, val]) => (
              <p key={k}><span className="text-slate-500">{k.replaceAll("_", " ")}</span> <span className="break-all font-mono text-xs">{String(val)}</span></p>
            ))}
          </dl>
        </Card>
      )}
    </div>
  );
}

function FailuresTab({ analysis }) {
  if (!analysis) return <Missing command="make ieee-analysis" />;
  return (
    <div className="space-y-6">
      <Card title="What didn't work">
        {analysis.findings.length === 0 ? <p className="text-sm text-slate-500">No findings yet.</p> : (
          <ul className="space-y-3">
            {analysis.findings.map((f) => (
              <li key={f.title} className="rounded-lg border border-slate-200 p-3">
                <p className="font-medium text-slate-900">{f.title}</p>
                <p className="text-sm text-slate-600">{f.detail}</p>
                <p className="mt-1 font-mono text-xs text-slate-500">{f.evidence}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {analysis.weakest_segments.length > 0 && (
        <Card title="Weakest segments on validation (fraud caught)">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-2">Segment</th><th>Transactions</th><th>Fraud</th><th>Caught</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {analysis.weakest_segments.map((s) => (
                <tr key={s.segment}><td className="py-2">{s.segment}</td><td>{s.transactions.toLocaleString("en-IN")}</td><td>{s.fraud}</td>
                  <td className={s.recall < 0.5 ? "font-semibold text-rose-600" : ""}>{pct(s.recall, 0)}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
