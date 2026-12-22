import React, { useRef, useState } from "react";

export default function ContractUpload({
  matter,
  contracts,
  workflows,
  onUpload,
  onStartWorkflow,
  onSelectRun,
}) {
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [parties, setParties] = useState("");
  const [uploading, setUploading] = useState(false);
  const [startingId, setStartingId] = useState(null);

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    try {
      await onUpload({ matterId: matter.id, parties, file });
      setFile(null);
      setParties("");
      if (fileInputRef.current) fileInputRef.current.value = "";
    } finally {
      setUploading(false);
    }
  }

  async function handleStart(contractId) {
    setStartingId(contractId);
    try {
      await onStartWorkflow(contractId);
    } finally {
      setStartingId(null);
    }
  }

  return (
    <div className="card">
      <h2>Contracts — {matter.name}</h2>

      <form onSubmit={handleUpload} style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 18 }}>
        <div
          className="dropzone"
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (e.dataTransfer.files?.[0]) setFile(e.dataTransfer.files[0]);
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.csv,.json,.docx"
            style={{ display: "none" }}
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          {file ? (
            <strong>Selected: {file.name} ({(file.size / 1024).toFixed(1)} KB)</strong>
          ) : (
            <span style={{ color: "var(--text-muted)", fontSize: "0.86rem" }}>
              Click or drag & drop a synthetic contract (<code>.pdf</code>, <code>.docx</code>, <code>.csv</code>, <code>.json</code>)
            </span>
          )}
        </div>

        <div className="grid-2">
          <input
            className="input"
            placeholder="Parties (e.g. Acme Corp / TechServ Ltd)"
            value={parties}
            onChange={(e) => setParties(e.target.value)}
          />
          <button className="btn btn-primary" type="submit" disabled={!file || uploading}>
            {uploading ? "Uploading..." : "Upload Contract"}
          </button>
        </div>
      </form>

      {contracts.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Parties</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {contracts.map((c) => {
              const latestRun = workflows.find((w) => w.contract_id === c.id);
              return (
                <tr key={c.id}>
                  <td><strong>{c.filename}</strong></td>
                  <td>{c.parties || "—"}</td>
                  <td><span className="badge badge-info">{c.status}</span></td>
                  <td style={{ display: "flex", gap: 8 }}>
                    <button
                      className="btn btn-primary"
                      disabled={startingId === c.id}
                      onClick={() => handleStart(c.id)}
                    >
                      {startingId === c.id ? "Running AI..." : "Run Review"}
                    </button>
                    {latestRun && (
                      <button className="btn btn-ghost" onClick={() => onSelectRun(latestRun.run_id)}>
                        Inspect Run
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}
