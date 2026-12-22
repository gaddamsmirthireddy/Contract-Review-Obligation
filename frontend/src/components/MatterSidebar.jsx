import React, { useState } from "react";

export default function MatterSidebar({ matters, selectedMatter, onSelect, onCreate }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      await onCreate({ name: name.trim(), description: description.trim() });
      setName("");
      setDescription("");
    } finally {
      setCreating(false);
    }
  }

  return (
    <aside className="sidebar">
      <div>
        <h3 style={{ margin: "0 0 8px 0", fontSize: "0.95rem" }}>Legal Matters</h3>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <input
            className="input"
            placeholder="New matter title..."
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <input
            className="input"
            placeholder="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <button className="btn btn-primary" type="submit" disabled={creating || name.trim().length < 2}>
            {creating ? "Creating..." : "+ Create Matter"}
          </button>
        </form>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8, overflowY: "auto" }}>
        {matters.length === 0 && (
          <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
            No matters yet. Create one above to begin.
          </div>
        )}
        {matters.map((m) => (
          <div
            key={m.id}
            className={`matter-item ${selectedMatter?.id === m.id ? "active" : ""}`}
            onClick={() => onSelect(m)}
          >
            <div className="title">{m.name}</div>
            {m.description && <div className="meta">{m.description}</div>}
          </div>
        ))}
      </div>
    </aside>
  );
}
