import React, { useState } from "react";

export default function CounselReviewGate({ runDetail, clauses, onSubmitDecision }) {
  const [tab, setTab] = useState("deviations");
  const [rationale, setRationale] = useState("");
  const [reviewerId, setReviewerId] = useState("user-counsel-1");
  const [submitting, setSubmitting] = useState(false);

  if (!runDetail) return null;

  const evidenceByClause = {};
  for (const ev of runDetail.evidence || []) {
    if (!evidenceByClause[ev.clause_code]) evidenceByClause[ev.clause_code] = [];
    evidenceByClause[ev.clause_code].push(ev);
  }

  async function handleDecision(decision) {
    if (rationale.trim().length < 3) return;
    setSubmitting(true);
    try {
      await onSubmitDecision(runDetail.run_id, {
        decision,
        rationale: rationale.trim(),
        reviewer_id: reviewerId.trim() || "user-counsel-1",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="card">
      <h2>Evidence, Obligations & Counsel Review Gate</h2>

      <div className="tabs">
        <button
          className={`tab ${tab === "deviations" ? "active" : ""}`}
          onClick={() => setTab("deviations")}
        >
          Deviations & Evidence ({runDetail.deviations?.length || 0})
        </button>
        <button
          className={`tab ${tab === "obligations" ? "active" : ""}`}
          onClick={() => setTab("obligations")}
        >
          Obligations ({runDetail.obligations?.length || 0})
        </button>
        <button
          className={`tab ${tab === "clauses" ? "active" : ""}`}
          onClick={() => setTab("clauses")}
        >
          Segmented Clauses ({clauses?.length || 0})
        </button>
      </div>

      {tab === "deviations" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {(runDetail.deviations || []).map((dev, i) => {
            const chunks = evidenceByClause[dev.clause_code] || [];
            const isNotEvidenced = dev.status === "NOT_EVIDENCED";
            return (
              <div
                key={`${dev.clause_code}-${i}`}
                style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12 }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <strong>
                    {dev.clause_code} — {dev.clause_type}
                  </strong>
                  <span
                    className={`badge ${
                      isNotEvidenced
                        ? "badge-danger"
                        : dev.status === "COMPLIANT"
                        ? "badge-success"
                        : "badge-warning"
                    }`}
                  >
                    {dev.status}
                  </span>
                </div>
                <p style={{ margin: "4px 0 8px 0", fontSize: "0.86rem" }}>{dev.description}</p>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  <div><strong>Contract Citation:</strong> {dev.contract_citation}</div>
                  <div><strong>Playbook Citation:</strong> {dev.playbook_citation}</div>
                </div>
                {chunks.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    <strong style={{ fontSize: "0.78rem" }}>Top-{chunks.length} Retrieved Playbook Chunks:</strong>
                    {chunks.map((c) => (
                      <div key={c.chunk_id} className="evidence-box">
                        <div style={{ fontWeight: 600 }}>
                          {c.citation} (Similarity: {(c.score * 100).toFixed(1)}%)
                        </div>
                        <div style={{ marginTop: 2 }}>{c.text}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {tab === "obligations" && (
        <table className="table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Summary</th>
              <th>Party</th>
              <th>Owner</th>
              <th>Due Date</th>
              <th>Renewal / Notice</th>
              <th>Flag</th>
            </tr>
          </thead>
          <tbody>
            {(runDetail.obligations || []).map((obl) => (
              <tr key={obl.obligation_code}>
                <td><strong>{obl.obligation_code}</strong></td>
                <td>{obl.obligation_summary}</td>
                <td>{obl.party}</td>
                <td>{obl.owner}</td>
                <td>{obl.due_date}</td>
                <td>
                  <div style={{ fontSize: "0.78rem" }}>
                    <div>{obl.renewal_terms}</div>
                    <div style={{ color: "var(--text-muted)" }}>{obl.notice_details}</div>
                  </div>
                </td>
                <td>
                  {obl.uncertain ? (
                    <span className="badge badge-warning">UNCERTAIN</span>
                  ) : (
                    <span className="badge badge-success">VERIFIED</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {tab === "clauses" && (
        <table className="table">
          <thead>
            <tr>
              <th>Code</th>
              <th>Type</th>
              <th>Page</th>
              <th>Source Text</th>
            </tr>
          </thead>
          <tbody>
            {(clauses || []).map((cl) => (
              <tr key={cl.id}>
                <td><strong>{cl.clause_code}</strong></td>
                <td><span className="badge badge-info">{cl.clause_type}</span></td>
                <td>{cl.page_number}</td>
                <td style={{ fontSize: "0.82rem" }}>{cl.source_text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {runDetail.status === "AWAITING_REVIEW" && (
        <div
          style={{
            marginTop: 18,
            padding: 16,
            borderRadius: 8,
            background: "var(--warning-soft)",
            border: "1px solid #fcd34d",
          }}
        >
          <h3 style={{ margin: "0 0 8px 0", color: "var(--warning)" }}>
            Human-in-the-Loop Counsel Review Gate
          </h3>
          <p style={{ margin: "0 0 12px 0", fontSize: "0.85rem" }}>
            Workflow execution is paused. Legal conclusions cannot be published until authorized counsel approves or rejects.
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <input
              className="input"
              placeholder="Reviewer ID (e.g. user-counsel-1)"
              value={reviewerId}
              onChange={(e) => setReviewerId(e.target.value)}
            />
            <textarea
              className="textarea"
              placeholder="Enter mandatory counsel rationale (min 3 characters)..."
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
            />
            <div style={{ display: "flex", gap: 10 }}>
              <button
                className="btn btn-success"
                disabled={submitting || rationale.trim().length < 3}
                onClick={() => handleDecision("APPROVED")}
              >
                {submitting ? "Submitting..." : "Approve & Generate Report"}
              </button>
              <button
                className="btn btn-danger"
                disabled={submitting || rationale.trim().length < 3}
                onClick={() => handleDecision("REJECTED")}
              >
                Reject Contract Review
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
