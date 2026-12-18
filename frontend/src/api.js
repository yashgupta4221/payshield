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

export const api = {
  health: () => request("/health"),
  model: () => request("/risk/model"),
  stats: () => request("/payments/stats"),
  payments: (params = {}) => request(`/payments?${new URLSearchParams(params)}`),
  payment: (id) => request(`/payments/${id}`),
  simulate: (count) => request("/simulate", { method: "POST", body: JSON.stringify({ count }) }),
};
