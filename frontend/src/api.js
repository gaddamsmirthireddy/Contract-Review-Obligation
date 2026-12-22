const API_BASE = "/api/v1";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.message || data.detail || `Request failed (${res.status})`;
    const err = new Error(msg);
    err.status = res.status;
    err.code = data.error_code;
    throw err;
  }
  return data;
}

export const api = {
  health: async () => {
    const res = await fetch("/health");
    return res.json();
  },

  listMatters: () => request("/matters"),
  createMatter: (payload) =>
    request("/matters", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  listMatterContracts: (matterId) => request(`/matters/${matterId}/contracts`),

  uploadContract: ({ matterId, parties, effectiveDate, expiryDate, file }) => {
    const form = new FormData();
    form.append("matter_id", matterId);
    form.append("parties", parties || "");
    form.append("effective_date", effectiveDate || "");
    form.append("expiry_date", expiryDate || "");
    form.append("file", file);
    return request("/contracts/upload", { method: "POST", body: form });
  },
  getContractClauses: (contractId) => request(`/contracts/${contractId}/clauses`),

  listWorkflows: (matterId) =>
    request(matterId ? `/workflow?matter_id=${encodeURIComponent(matterId)}` : "/workflow"),
  startWorkflow: (payload) =>
    request("/workflow/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getWorkflowState: (runId) => request(`/workflow/${runId}/state`),
  submitCounselDecision: (runId, payload) =>
    request(`/workflow/${runId}/counsel-decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getWorkflowReport: (runId) => request(`/workflow/${runId}/report`),
};
