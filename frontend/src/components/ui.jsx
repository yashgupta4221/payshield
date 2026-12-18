// Small reusable UI pieces shared by every page.

export const inr = (value) =>
  `₹${Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

export const pct = (value, digits = 1) => `${(Number(value || 0) * 100).toFixed(digits)}%`;

export function Card({ title, action, children, className = "" }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {title && <h2 className="text-sm font-semibold text-slate-700">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint, tone = "slate" }) {
  const tones = {
    slate: "text-slate-900",
    green: "text-emerald-600",
    amber: "text-amber-600",
    red: "text-rose-600",
    indigo: "text-indigo-600",
  };
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${tones[tone]}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const DECISION_STYLE = {
  APPROVE: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  REVIEW: "bg-amber-50 text-amber-700 ring-amber-200",
  BLOCK: "bg-rose-50 text-rose-700 ring-rose-200",
};

const STATUS_STYLE = {
  approved: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  in_review: "bg-amber-50 text-amber-700 ring-amber-200",
  blocked: "bg-rose-50 text-rose-700 ring-rose-200",
};

export function DecisionBadge({ decision }) {
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${DECISION_STYLE[decision] || "bg-slate-50 text-slate-600 ring-slate-200"}`}>
      {decision}
    </span>
  );
}

export function StatusBadge({ status }) {
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${STATUS_STYLE[status] || "bg-slate-50 text-slate-600 ring-slate-200"}`}>
      {String(status).replace("_", " ")}
    </span>
  );
}

export function RiskBar({ score, review, block }) {
  // A 0-1 bar with markers where REVIEW and BLOCK start.
  const color = score >= block ? "bg-rose-500" : score >= review ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div className="relative h-3 w-full rounded-full bg-slate-100">
      <div className={`h-3 rounded-full ${color}`} style={{ width: `${Math.max(score * 100, 1)}%` }} />
      {[review, block].map((t, i) => (
        <div key={i} className="absolute -top-1 h-5 w-0.5 bg-slate-700" style={{ left: `${t * 100}%` }}
             title={i === 0 ? `Review from ${t}` : `Block from ${t}`} />
      ))}
    </div>
  );
}

export function Loading() {
  return <p className="py-10 text-center text-sm text-slate-500">Loading…</p>;
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return (
    <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
      {String(error.message || error)}
    </div>
  );
}
