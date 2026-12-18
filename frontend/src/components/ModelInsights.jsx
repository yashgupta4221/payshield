import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { api } from "../api.js";
import { Card, pct } from "./ui.jsx";

const PATTERN = { card_testing: "Card testing", account_takeover: "Account takeover", new_account_fraud: "Fake new account" };

// What the model relies on, whether its scores mean what they say, and where it fails.
export default function ModelInsights() {
  const [data, setData] = useState(null);
  useEffect(() => { api.insights().then(setData).catch(() => setData(null)); }, []);
  if (!data) return null;

  const calibration = data.calibration.map((c) => ({ bin: c.bin, Predicted: c.predicted * 100, Actual: c.actual * 100 }));

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card title="What the model relies on">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={data.feature_importance} layout="vertical" margin={{ left: 40 }}>
            <XAxis type="number" hide />
            <YAxis type="category" dataKey="feature" width={130} tick={{ fontSize: 11 }}
              tickFormatter={(f) => f.replaceAll("_", " ")} />
            <Tooltip formatter={(v) => `${v}%`} />
            <Bar dataKey="importance" fill="#6366f1" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </Card>

      <Card title="Can the scores be trusted? (calibration)">
        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={calibration}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="bin" tick={{ fontSize: 10 }} />
            <YAxis unit="%" tick={{ fontSize: 11 }} />
            <Tooltip formatter={(v) => `${Number(v).toFixed(1)}%`} />
            <Legend />
            <Line dataKey="Predicted" stroke="#94a3b8" strokeDasharray="5 4" />
            <Line dataKey="Actual" stroke="#e11d48" />
          </LineChart>
        </ResponsiveContainer>
        <p className="mt-2 text-xs text-slate-500">
          If the lines are close, a score of 0.3 really means about 30% fraud. Brier score {data.brier_score} (lower is better).
        </p>
      </Card>

      <Card title="Where the model is weakest">
        <ul className="space-y-3 text-sm">
          {data.by_pattern.map((p) => (
            <li key={p.pattern}>
              <div className="flex justify-between">
                <span className="font-medium">{PATTERN[p.pattern] || p.pattern}</span>
                <span className="tabular-nums">{pct(p.caught_rate, 0)} caught</span>
              </div>
              <div className="mt-1 h-2 rounded-full bg-slate-100">
                <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${p.caught_rate * 100}%` }} />
              </div>
              <p className="mt-0.5 text-xs text-slate-500">{p.fraud_payments} fraud payments · {pct(p.blocked_rate, 0)} blocked outright</p>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-xs text-slate-500">
          False alarms: {pct(data.false_alarm_rate)} of honest payments sent to review or blocked (test split).
        </p>
      </Card>
    </div>
  );
}
