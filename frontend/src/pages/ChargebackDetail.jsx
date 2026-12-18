import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { Card, ErrorBox, Loading, inr, pct } from "../components/ui.jsx";
import { CB_STATUS } from "./Chargebacks.jsx";

const toBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result).split(",")[1]);
  reader.onerror = reject;
  reader.readAsDataURL(file);
});

export default function ChargebackDetail() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  const [draft, setDraft] = useState("");
  const [values, setValues] = useState({});
  const [approver, setApprover] = useState("");
  const [error, setError] = useState(null);

  const show = (detail) => { setD(detail); setDraft(detail.draft); setValues(detail.chargeback.evidence || {}); setError(null); };
  useEffect(() => { api.chargeback(id).then(show).catch(setError); }, [id]);

  const run = async (promise) => { try { show(await promise); } catch (e) { setError(e); } };

  if (!d) return error ? <ErrorBox error={error} /> : <Loading />;
  const cb = d.chargeback;
  const open = cb.status === "open";
  const rec = d.recommendation;
  const approvedNow = !!d.approval && d.approval.response_text === draft;
  const canExport = !!d.approval && (!open || approvedNow);

  const upload = async (item, file) => {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) { setError(new Error("File is larger than 2 MB")); return; }
    run(api.uploadEvidence(id, { evidence_item: item, filename: file.name,
      content_type: file.type || "application/octet-stream", data_base64: await toBase64(file) }));
  };

  return (
    <div className="space-y-6">
      <Link to="/chargebacks" className="text-sm text-brand-700 hover:underline">← All chargebacks</Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="font-mono text-xl font-semibold">{cb.id}</h1>
        <span className={`rounded-full px-2 py-0.5 text-xs ring-1 ${CB_STATUS[cb.status]}`}>{cb.status}</span>
        <span className="text-sm text-slate-500">{d.reason_label} · {inr(cb.amount)} · respond by {new Date(cb.due_by).toLocaleDateString("en-IN")}</span>
      </header>

      <ErrorBox error={error} />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Original payment">
          <dl className="space-y-1 text-sm">
            <p><span className="text-slate-500">Payment</span> <Link to={`/payments/${d.payment.id}`} className="font-mono text-brand-700">{d.payment.id}</Link></p>
            <p><span className="text-slate-500">Customer</span> {d.payment.customer_id}</p>
            <p><span className="text-slate-500">Method</span> {d.payment.payment_method.replace("_", " ")}</p>
            <p><span className="text-slate-500">Fraud score at the time</span> <b>{d.payment.risk_score.toFixed(3)}</b> ({d.payment.decision})</p>
          </dl>
        </Card>

        <Card title="Should we fight it?" className="lg:col-span-2">
          <div className="flex flex-wrap items-center gap-6">
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">Evidence complete</p>
              <p className="text-2xl font-semibold">{pct(d.completeness, 0)}</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">Estimated win chance</p>
              <p className="text-2xl font-semibold">{pct(d.win_chance, 0)}</p>
            </div>
            <div className={`rounded-lg px-4 py-2 ${rec.action === "fight" ? "bg-emerald-50 text-emerald-800" : "bg-slate-100 text-slate-700"}`}>
              <p className="font-semibold">Recommendation: {rec.action === "fight" ? "Fight" : "Accept and refund"}</p>
              <p className="text-xs">{rec.why}</p>
            </div>
          </div>
          <p className="mt-3 text-xs text-slate-500">The win chance is a rule of thumb (more evidence → better odds; a payment our model found risky is probably real fraud), not a trained model.</p>
        </Card>
      </div>

      <Card title="Evidence checklist">
        <ul className="divide-y divide-slate-100">
          {d.checklist.map((item) => (
            <li key={item.item} className="flex flex-wrap items-center gap-3 py-3 text-sm">
              <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs text-white ${item.provided ? "bg-emerald-500" : "bg-slate-300"}`}>
                {item.provided ? "✓" : ""}
              </span>
              <span className="w-80 font-medium text-slate-700">{item.label}</span>
              {item.type === "bool" ? (
                <label className="flex items-center gap-2">
                  <input type="checkbox" disabled={!open} checked={!!values[item.item]}
                    onChange={(e) => setValues({ ...values, [item.item]: e.target.checked })} /> Yes
                </label>
              ) : (
                <input disabled={!open} value={values[item.item] || ""} placeholder="Type details…"
                  onChange={(e) => setValues({ ...values, [item.item]: e.target.value })}
                  className="min-w-64 flex-1 rounded-lg border border-slate-300 px-3 py-1.5" />
              )}
              {open && (
                <label className="cursor-pointer text-brand-700 hover:underline">
                  {item.has_file ? "Add another file" : "Attach file"}
                  <input type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" className="hidden" onChange={(e) => upload(item.item, e.target.files[0])} />
                </label>
              )}
            </li>
          ))}
        </ul>
        {d.files.length > 0 && (
          <div className="mt-3 text-sm">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Attached files</p>
            {d.files.map((f) => (
              <a key={f.id} href={`/api/chargebacks/${id}/files/${f.id}`} target="_blank" rel="noreferrer"
                className="mr-4 text-brand-700 hover:underline">{f.filename} ({Math.ceil(f.size_bytes / 1024)} KB)</a>
            ))}
          </div>
        )}
        {open && (
          <button onClick={() => run(api.updateEvidence(id, values))}
            className="mt-4 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white hover:bg-brand-800">Save evidence</button>
        )}
      </Card>

      <Card title={open ? "Draft reply to the bank (edit, then approve)" : "Reply sent to the bank"}>
        <textarea value={draft} onChange={(e) => setDraft(e.target.value)} disabled={!open} rows={16}
          className="w-full rounded-lg border border-slate-300 p-3 font-mono text-xs" />

        {open && (
          <div className={`mt-3 rounded-lg px-4 py-3 text-sm ring-1 ${approvedNow ? "bg-emerald-50 text-emerald-800 ring-emerald-200"
            : d.approval ? "bg-amber-50 text-amber-800 ring-amber-200" : "bg-slate-50 text-slate-700 ring-slate-200"}`}>
            {approvedNow ? (
              <p>✓ Approved by <b>{d.approval.approved_by}</b> on {new Date(d.approval.approved_at).toLocaleString("en-IN")}. You can now download the evidence pack or send it.</p>
            ) : d.approval ? (
              <p>The text was edited after {d.approval.approved_by} approved it. It needs approval again before export or sending.</p>
            ) : (
              <p>Step 1: a person must read and approve this exact text. Export and sending stay locked until then.</p>
            )}
            {!approvedNow && (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <input value={approver} onChange={(e) => setApprover(e.target.value)} placeholder="Your name"
                  className="w-48 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900" />
                <button onClick={() => run(api.approveChargeback(id, draft, approver))} disabled={approver.trim().length < 2}
                  className="rounded-lg bg-brand-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-50">
                  I have checked this reply — approve
                </button>
              </div>
            )}
          </div>
        )}

        <div className="mt-3 flex flex-wrap gap-2">
          {canExport && (
            <a href={`/api/chargebacks/${id}/export`}
              className="rounded-lg px-4 py-2 text-sm font-medium text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">Download evidence pack (.zip)</a>
          )}
          {open && (
            <>
              <button onClick={() => run(api.submitChargeback(id, draft))} disabled={!approvedNow}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-40">Send evidence to bank</button>
              <button onClick={() => run(api.acceptChargeback(id))}
                className="rounded-lg px-4 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50">Accept and refund</button>
            </>
          )}
          {cb.status === "submitted" && (
            <>
              <span className="self-center text-sm text-slate-500">Bank decision (record it when it arrives):</span>
              <button onClick={() => run(api.resolveChargeback(id, "won"))}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white">We won</button>
              <button onClick={() => run(api.resolveChargeback(id, "lost"))}
                className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white">We lost</button>
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
