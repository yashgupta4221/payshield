// Tiny wrapper around fetch. Every call goes to /api/..., which Vite forwards to FastAPI.
async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return body;
}

const post = (path, data) => request(path, { method: "POST", body: JSON.stringify(data) });

export const api = {
  health: () => request("/health"),
  model: () => request("/risk/model"),
  stats: () => request("/payments/stats"),
  payments: (params = {}) => request(`/payments?${new URLSearchParams(params)}`),
  payment: (id) => request(`/payments/${id}`),
  simulate: (count) => post("/simulate", { count }),
  score: (payment) => post("/risk/score", payment),
  createPayment: (payment) => post("/payments", payment),
  reviewQueue: () => request("/reviews/queue?limit=100"),
  review: (id, action, analyst, note) => post(`/payments/${id}/review`, { action, analyst, note }),
  costLab: (params) => request(`/risk/cost-lab?${new URLSearchParams(params)}`),
  pulseReplay: (params) => request(`/pulse/replay?${new URLSearchParams(params)}`),
  pulseUpload: (csv, window_hours, z_threshold) => post("/pulse/upload", { csv, window_hours, z_threshold }),
  pulseSample: () => request("/pulse/sample-csv"),
  rings: () => request("/rings"),
  ringGraph: (id) => request(`/rings/${id}`),
  chargebacks: (status) => request(`/chargebacks${status ? `?status=${status}` : ""}`),
  chargeback: (id) => request(`/chargebacks/${id}`),
  simulateChargebacks: (count) => post("/chargebacks/simulate", { count }),
  updateEvidence: (id, values) => request(`/chargebacks/${id}/evidence`, { method: "PATCH", body: JSON.stringify(values) }),
  uploadEvidence: (id, body) => post(`/chargebacks/${id}/files`, body),
  submitChargeback: (id, response_text) => post(`/chargebacks/${id}/submit`, { response_text }),
  acceptChargeback: (id) => post(`/chargebacks/${id}/accept`, {}),
  resolveChargeback: (id, outcome) => post(`/chargebacks/${id}/resolve`, { outcome }),
  insights: () => request("/risk/insights"),
  scoreBatch: (csv) => post("/risk/score-batch", { csv }),
  optimalThresholds: (params) => request(`/risk/optimal-thresholds?${new URLSearchParams(params)}`),
  returnsModel: () => request("/returns/model"),
  scoreReturn: (order) => post("/returns/score", order),
  scenarios: () => request("/evidence/scenarios"),
  sensitivity: (params) => request(`/evidence/sensitivity?${new URLSearchParams(params)}`),
  errorAnalysis: (segment) => request(`/evidence/errors?segment=${segment}`),
  cases: () => request("/evidence/cases"),
  prCurves: () => request("/evidence/pr-curves"),
  benchmark: (runs) => request(`/evidence/benchmark?runs=${runs}`, { method: "POST" }),
  neighbourhood: (id, hops) => request(`/rings/payment/${encodeURIComponent(id)}?hops=${hops}`),
  neighbourhoodExamples: () => request("/rings/payment/examples"),
  approveChargeback: (id, response_text, approved_by) => post(`/chargebacks/${id}/approve`, { response_text, approved_by }),
  returnsBatch: (csv) => post("/returns/score-batch", { csv }),
  returnsSample: () => request("/returns/sample-csv"),
  ieeeStatus: () => request("/ieee/status"),
  ieeeReport: (name) => request(`/ieee/reports/${name}`),
  ieeeTransactions: (params) => request(`/ieee/transactions?${new URLSearchParams(params)}`),
};
