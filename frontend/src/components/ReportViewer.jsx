import React from "react";

export default function ReportViewer({ runDetail, reportData }) {
  if (!runDetail) return null;

  if (runDetail.status !== "COMPLETED" || !reportData?.report) {
    return (
      <div className="card">
        <h2>Final Evidence-Linked Report</h2>
        <div className="alert alert-warning">
          <strong>Report Locked:</strong> Final legal conclusions are blocked by policy until
          authorized Legal Counsel records an <strong>APPROVED</strong> decision.
        </div>
      </div>
    );
  }

  const rpt = reportData.report;
  const summary = rpt.summary || {};
  const approval = rpt.counsel_approval || {};

  function downloadJson() {
    const blob = new Blob([JSON.stringify(rpt, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `contract_report_${rpt.contract_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
        <h2 style={{ margin: 0 }}>Final Evidence-Linked Report</h2>
        <button className="btn btn-primary" onClick={downloadJson}>
          Export JSON Report
        </button>
      </div>

      <div className="alert alert-success" style={{ marginBottom: 14 }}>
        <strong>Approved by {approval.reviewer_id}</strong> on{" "}
        {approval.reviewed_at ? new Date(approval.reviewed_at).toLocaleString() : "—"} —{" "}
        <em>"{approval.rationale}"</em>
      </div>

      <div className="grid-4" style={{ marginBottom: 14 }}>
        <div className="kpi">
          <div className="val">{summary.total_clauses ?? 0}</div>
          <div className="lbl">Clauses Analyzed</div>
        </div>
        <div className="kpi">
          <div className="val">{summary.total_deviations ?? 0}</div>
          <div className="lbl">Playbook Deviations</div>
        </div>
        <div className="kpi">
          <div className="val">{summary.total_obligations ?? 0}</div>
          <div className="lbl">Obligations Extracted</div>
        </div>
        <div className="kpi">
          <div className="val">{summary.uncertain_obligations ?? 0}</div>
          <div className="lbl">Uncertain Flags</div>
        </div>
      </div>

      <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
        <strong>Knowledge References:</strong>{" "}
        {(rpt.knowledge_references || []).join(", ") || "None"}
      </div>
    </div>
  );
}
