# 🎤 TCS Semi-Finals Presentation Talk Track

> **Project:** Contract Review & Obligation Management Agent  
> **Tagline:** Evidence-Grounded, Human-Controlled RAG & Agentic AI

---

## 1. Opening Hook (30 sec)
> *"Legal teams spend hours manually checking contracts against internal playbooks—and generic AI tools risk hallucinations or publishing unreviewed legal advice. Our agent automates clause discovery, playbook comparison, and obligation tracking using RAG and an 8-node LangGraph workflow—while strictly enforcing a Human Counsel Gate before any conclusion can be published."*

---

## 2. Live Demo Flow (3–4 min)

1. **Create Matter & Upload Real PDF (`contract_synth_005.pdf`):**
   - Show **PyMuPDF** text extraction + **local heading segmentation (0 LLM calls)** in action.
2. **Show LangGraph Pipeline Stepper (Nodes 1–6 → Paused at 7):**
   - Highlight **Matter Isolation** (`matter_id` namespace in ChromaDB) and **Batched Deviation Analysis (1 LLM call)** + **Obligation Extraction (1 LLM call)**.
   - Show **`Validation: PASS`** (deterministic schema checks on dates, amounts, citations, and secret-leakage).
3. **Inspect Evidence & Obligations:**
   - Show **Top-3 Retrieved Playbook Chunks** with similarity scores and exact **Contract + Playbook Citations**.
   - Show **Obligations** with **`UNCERTAIN`** flags where owner/dates were missing (never invented).
4. **Demonstrate Governance & RBAC:**
   - Point out **Final Report Locked (`403 Forbidden`)** until Counsel approves.
   - *(Optional highlight)* Trying to approve as `user-business-1` is blocked (`403`); approving as `user-counsel-1` unlocks **Node 8 (Reporting)**, **Audit Log**, and **Export JSON Report**.
5. **Show Safety Edge Cases (`TEST_SCENARIOS.md`):**
   - Mention `contract_synth_003_no_evidence.json` (`NOT_EVIDENCED` flag) and `contract_synth_004_injection.json` (`[REDACTED_UNTRUSTED_DIRECTIVE]`).

---

## 3. Alignment with BRD Evaluation Rubric (100%)

| Evaluation Area | Weight | What We Implemented |
|---|---|---|
| **RAG Pipeline & Retrieval** | **25%** | PyMuPDF + pandas, 500–800 char chunking, `all-MiniLM-L6-v2`, ChromaDB/FAISS, top-3 citations, `NOT_EVIDENCED` threshold |
| **Agentic AI (LangGraph)** | **20%** | Predefined 8-node `StateGraph` + `Manual Review Path`, `interrupt()` / `Command(resume=...)` |
| **Core Functional Workflow** | **15%** | Versioned FastAPI `/api/v1`, SQLAlchemy 2.0 ORM (13 entities), React + Vite SPA |
| **Evidence-Grounded Output** | **15%** | Contract + playbook citations on every deviation; `UNCERTAIN` flag on missing obligation fields |
| **Safety, Privacy & Control** | **10%** | Counsel RBAC (`403`), prompt-injection sanitizer, PII detector, log secret redaction, matter isolation |
| **Testing & Error Handling** | **10%** | **50+ automated `pytest` tests (~88% coverage)** + `postman_collection.json` |
| **Documentation & Demo** | **5%** | `README.md`, `architecture.md`, `DEMO_SCRIPT.md`, `PROJECT_IMPLEMENTATION_AND_DEPLOYMENT.md` |

---

## 4. Quick Judge Q&A Cheat-Sheet

- **Q: How do you prevent AI hallucinations?**  
  *A: Three layers: (1) Top-3 RAG grounding with similarity threshold (`<0.35` → `NOT_EVIDENCED`, never sent to LLM), (2) prompt rules requiring verbatim citations and `UNCERTAIN` for missing values, and (3) deterministic `Validation Node` schema checks.*
- **Q: What happens if the LLM API fails or returns bad JSON?**  
  *A: Exponential-backoff retry on transient `503`/`429` errors; if it still fails, the graph routes cleanly to `Manual Review Path` (`MANUAL_REVIEW`) without crashing or publishing unvalidated output.*
- **Q: How do you ensure Client A's data isn't leaked to Client B?**  
  *A: Every vector store collection is strictly namespaced by `matter_id`, and `vector_store.py` rejects empty `matter_id` queries.*
- **Q: What would you add to take this to production?**  
  *A: Swap `MemorySaver` → `PostgresSaver`, SQLite → PostgreSQL + `pgvector`, add OAuth2/JWT SSO, Celery/Redis async workers, and Tesseract OCR for scanned PDFs.*
