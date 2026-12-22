import React, { useState } from "react";

const MANDATORY_NODES = [
  "Secure Intake Node",
  "Clause Segmentation Node",
  "Legal Retrieval Node",
  "Deviation Analysis Node",
  "Obligation Extraction Node",
  "Validation Node",
  "Counsel Review Node",
  "Reporting Node",
];

function statusBadgeClass(status) {
  if (status === "COMPLETED" || status === "PASS" || status === "APPROVED") return "badge-success";
  if (status === "AWAITING_REVIEW" || status === "IN_PROGRESS") return "badge-warning";
  if (status === "MANUAL_REVIEW" || status === "REJECTED" || status === "FAIL" || status === "ERROR")
    return "badge-danger";
  return "badge-neutral";
}

export default function WorkflowStepper({ runDetail }) {
  const [showAudit, setShowAudit] = useState(false);
  if (!runDetail) return null;

  const history = new Set(runDetail.node_history || []);

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>LangGraph Workflow Execution</h2>
          <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
            Run ID: <code>{runDetail.run_id}</code>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className={`badge ${statusBadgeClass(runDetail.validation_status)}`}>
            Validation: {runDetail.validation_status}
          </span>
          <span className={`badge ${statusBadgeClass(runDetail.status)}`}>
            Status: {runDetail.status}
          </span>
          <button className="btn btn-ghost" onClick={() => setShowAudit((v) => !v)}>
            {showAudit ? "Hide Audit Log" : `Audit Log (${runDetail.audit_logs?.length || 0})`}
          </button>
        </div>
      </div>

      {runDetail.error_message && (
        <div className="alert alert-danger" style={{ marginBottom: 12 }}>
          <strong>Controlled Exception / Manual Review:</strong> {runDetail.error_message}
        </div>
      )}

      <div className="stepper">
        {MANDATORY_NODES.map((node, idx) => {
          const executed = history.has(node);
          const isAwaitingHere =
            node === "Counsel Review Node" && runDetail.status === "AWAITING_REVIEW";
          let cls = "step-node";
          if (isAwaitingHere) cls += " active";
          else if (executed) cls += " done";

          return (
            <div key={node} className={cls}>
              <div>{idx + 1}. {node.replace(" Node", "")}</div>
              <div style={{ fontSize: "0.68rem", marginTop: 2 }}>
                {isAwaitingHere ? "Awaiting Counsel" : executed ? "Completed" : "Pending"}
              </div>
            </div>
          );
        })}
      </div>

      {showAudit && (
        <div style={{ marginTop: 14, maxHeight: 220, overflowY: "auto" }}>
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Event</th>
                <th>Actor</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              {(runDetail.audit_logs || []).map((log) => (
                <tr key={log.id}>
                  <td>{new Date(log.timestamp).toLocaleTimeString()}</td>
                  <td><span className="badge badge-neutral">{log.event_type}</span></td>
                  <td>{log.actor_id}</td>
                  <td>{log.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
