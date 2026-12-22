# 🎬 Live Demonstration Script

> **BRD §11 Demonstration Checklist:** Show retrieved chunks, node transitions, validation, human approval, and final report.

---

## Pre-Demo Checklist

1. Ensure `.env` in the project root has a valid `LLM_PROVIDER` and `LLM_API_KEY`.
2. Index the approved playbook (if not already done):
   ```powershell
   .\venv\Scripts\python.exe -m backend.rag.indexer --source knowledge_pack/playbooks --matter-id GLOBAL_PLAYBOOK
   ```
3. Start the Backend (Terminal 1):
   ```powershell
   .\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
4. Start the Frontend (Terminal 2):
   ```powershell
   cd frontend
   npm run dev
   ```
5. Open **http://localhost:3000/**.

---

## 5-Minute Walkthrough

### Step 1 — Create Matter & Upload Synthetic Contract
1. In the left sidebar, create a matter: **`Demo — Acme MSA Review`**.
2. Upload **`data/synthetic_cases/contract_synth_001.json`**.
3. Click **Run Review**.

### Step 2 — Show LangGraph Node Transitions & Validation
1. Point out the **LangGraph Workflow Execution** stepper:
   - Nodes 1–6 (`Secure Intake` → `Clause Segmentation` → `Legal Retrieval` → `Deviation Analysis` → `Obligation Extraction` → `Validation`) show **Completed**.
   - Node 7 (`Counsel Review`) shows **Awaiting Counsel** (paused via LangGraph `interrupt()`).
   - Node 8 (`Reporting`) shows **Pending**.
2. Highlight **`Validation: PASS`** and expand **Audit Log** to show recorded node transitions.

### Step 3 — Show Retrieved Evidence Chunks & Obligations
1. Open the **Deviations & Evidence** tab:
   - Show the segmented clauses (`confidentiality`, `payment_terms`, `termination`, `renewal`).
   - Show the **Top-3 Retrieved Playbook Chunks** with similarity scores and citation references (`[1] Source: ...`).
   - Show both **Contract Citation** and **Playbook Citation** on each deviation.
2. Open the **Obligations** tab:
   - Show extracted party, due date, renewal/notice terms, and **`UNCERTAIN`** badges where owner/details were missing.

### Step 4 — Demonstrate Human-in-the-Loop Counsel Gate
1. Scroll to **Final Evidence-Linked Report** — show that it is **Locked** (`Report Locked` banner; `GET /api/v1/workflow/{run_id}/report` returns `403 Forbidden`).
2. In the **Counsel Review Gate** panel, enter a rationale (e.g. *"Deviations reviewed and accepted for pilot."*) and click **Approve & Generate Report**.

### Step 5 — Show Final Evidence-Linked Report
1. Verify status updates to **`COMPLETED`** and Node 8 (`Reporting`) shows **Completed**.
2. Show the unlocked **Final Evidence-Linked Report** with:
   - Counsel approval stamp (reviewer ID, timestamp, rationale)
   - Summary KPIs (clauses, deviations, obligations, uncertain flags)
   - Knowledge references
3. Click **Export JSON Report** to download the complete audit-ready JSON artifact.
