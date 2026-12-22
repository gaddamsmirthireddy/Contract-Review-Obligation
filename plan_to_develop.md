# 🗺️ Plan to Develop — Contract Review & Obligation Management Agent

> **Phased, Priority-Ordered Development Plan**  
> Based on BRD v1.2 | Evaluation-Weight Aligned | RAG + LangGraph First

---

## Development Philosophy

Development follows a **RAG-first, graph-second, UI-last** approach aligned with the evaluation weighting:

| Priority | Concern | Eval Weight |
|---|---|---|
| P0 | RAG Pipeline + Evidence Retrieval | 25% |
| P1 | Agentic AI (LangGraph nodes) | 20% |
| P2 | Core Functional Workflow + Domain Logic | 15% + 15% |
| P3 | Safety, Privacy, Human Control | 10% |
| P4 | Testing + Error Handling | 10% |
| P5 | Documentation + Demonstration | 5% |

---

## Phase 0 — Project Bootstrap (Day 1)

**Goal:** Working skeleton; everyone can run the project.

### Tasks

- [ ] **0.1** Create Git repository with branch protection on `main`
- [ ] **0.2** Set up folder structure as per `architecture.md §8`
- [ ] **0.3** Create `requirements.txt` with all mandatory dependencies:
  - `fastapi`, `uvicorn`, `langchain`, `langgraph`, `langchain-openai` (or `ollama`)
  - `sentence-transformers`, `chromadb` (or `faiss-cpu`), `pymupdf`, `pandas`
  - `sqlalchemy`, `alembic`, `pydantic`, `pytest`, `python-dotenv`
- [ ] **0.4** Create `.env.example` with all required keys (no real values)
- [ ] **0.5** Add `.gitignore` (`.env`, `__pycache__`, `*.db`, `chroma_db/`, `venv/`)
- [ ] **0.6** Create `db/init_db.py` and all 11 SQLAlchemy ORM models
- [ ] **0.7** `FastAPI main.py` with health check endpoint (`GET /health`)
- [ ] **0.8** Create basic React (or HTML) app scaffold with placeholder pages
- [ ] **0.9** Prepare 3 synthetic contract test cases (PDF or JSON) in `/data/synthetic_cases/`
- [ ] **0.10** Prepare knowledge pack: 2–3 approved playbook documents in `/knowledge_pack/playbooks/`

**Exit Criteria:** `uvicorn main:app` starts; `GET /health` returns 200; DB initialized; test data present.

---

## Phase 1 — RAG Pipeline (Days 2–4) ⭐ HIGHEST PRIORITY

**Goal:** Fully functional evidence retrieval with top-3 chunks and citations.  
**Evaluation Weight: 25%**

### 1.1 — Document Loading

- [ ] **1.1.1** Implement `rag/loader.py` using **PyMuPDF** to load text-based PDFs
- [ ] **1.1.2** Implement **pandas** CSV/JSON loader for structured playbook data
- [ ] **1.1.3** Add file-type validation (allowlist: PDF, CSV, JSON) and size limit guard
- [ ] **1.1.4** Write unit test: `test_rag.py::test_loader_pdf`, `test_loader_csv`

### 1.2 — Chunking

- [ ] **1.2.1** Implement `rag/chunker.py`
  - Chunk size: **500–800 characters**
  - Overlap: **50–100 characters**
  - Attach metadata: `{source, page, clause_type, playbook_version}`
- [ ] **1.2.2** Write unit test: `test_chunker_size_bounds`, `test_chunker_metadata`

### 1.3 — Embedding

- [ ] **1.3.1** Implement `rag/embedder.py` using **Sentence Transformers** (`all-MiniLM-L6-v2`)
- [ ] **1.3.2** Support optional embedding API (configurable via `.env`)
- [ ] **1.3.3** Write unit test: `test_embedder_shape`, `test_embedder_deterministic`

### 1.4 — Vector Store

- [ ] **1.4.1** Implement `rag/vector_store.py` with **ChromaDB** (default) and **FAISS** option
- [ ] **1.4.2** Use `matter_id` as the **namespace** to enforce matter isolation
- [ ] **1.4.3** Implement index-and-persist (write path) and load-existing (read path)
- [ ] **1.4.4** Write unit test: `test_vector_store_isolation` (matter A cannot retrieve matter B data)

### 1.5 — Retriever

- [ ] **1.5.1** Implement `rag/retriever.py` with top-3 retrieval by cosine similarity
- [ ] **1.5.2** Build citation object: `{text, score, source, page, playbook_version, citation_ref}`
- [ ] **1.5.3** Implement **NOT EVIDENCED / INSUFFICIENT EVIDENCE** handler (threshold-based)
- [ ] **1.5.4** Write integration test: `test_retriever_top3`, `test_retriever_low_score_flag`

### 1.6 — Knowledge Pack Indexing CLI

- [ ] **1.6.1** Implement `python rag/loader.py --source <path>` CLI command to index entire knowledge pack
- [ ] **1.6.2** Log chunk count, embedding time, and index metadata

**Exit Criteria:** Running `python rag/loader.py --source knowledge_pack/` successfully indexes playbooks; querying returns top-3 chunks with citation objects.

---

## Phase 2 — LangGraph State Graph (Days 5–8) ⭐ HIGH PRIORITY

**Goal:** Predefined, non-self-modifying 8-node LangGraph workflow with shared state.  
**Evaluation Weight: 20%**

### 2.1 — Shared State

- [ ] **2.1.1** Define `graph/state.py` with `ContractReviewState` TypedDict (see `architecture.md §3`)
- [ ] **2.1.2** Ensure all mandatory fields are present and typed

### 2.2 — Node Implementation (one file per node)

Implement in this order (mirrors graph sequence):

- [ ] **2.2.1** `nodes/secure_intake.py` — parse + validate contract input, initialize state
- [ ] **2.2.2** `nodes/clause_segmentation.py` — extract clause types + source text using LLM
- [ ] **2.2.3** `nodes/legal_retrieval.py` — call RAG retriever, attach evidence to state
- [ ] **2.2.4** `nodes/deviation_analysis.py` — LLM-based deviation analysis vs. playbook benchmark (evidence-grounded prompt)
- [ ] **2.2.5** `nodes/obligation_extraction.py` — extract party/owner/dates; flag `UNCERTAIN` for missing values
- [ ] **2.2.6** `nodes/validation.py` — deterministic schema + safety + policy checks (no LLM); return PASS/FAIL
- [ ] **2.2.7** `nodes/counsel_review.py` — implement **human-in-the-loop INTERRUPT** with LangGraph `interrupt()` or checkpoint
- [ ] **2.2.8** `nodes/reporting.py` — generate final evidence-linked report JSON only after `counsel_decision == APPROVED`

### 2.3 — Graph Assembly

- [ ] **2.3.1** Implement `graph/graph.py` wiring all 8 nodes with `StateGraph`
- [ ] **2.3.2** Add conditional routing: Validation FAIL → Exception path; Counsel REJECTED → Rejection path
- [ ] **2.3.3** Add exception/error path node routing (retrieval failure → manual review)
- [ ] **2.3.4** Compile graph and verify node order

### 2.4 — Graph Tests

- [ ] **2.4.1** `test_graph.py::test_happy_path` — full end-to-end graph traversal
- [ ] **2.4.2** `test_graph.py::test_validation_fail_routes_to_exception`
- [ ] **2.4.3** `test_graph.py::test_counsel_reject_blocks_report`
- [ ] **2.4.4** `test_graph.py::test_model_failure_routes_to_manual_review`

**Exit Criteria:** `test_happy_path` passes end-to-end in <60 seconds; counsel review node correctly blocks report generation until `APPROVED`.

---

## Phase 3 — Backend API (Days 9–11)

**Goal:** REST API connecting frontend to graph + persistence.  
**Evaluation Weight: 15% (Core Functional Workflow)**

### 3.1 — API Routes

- [ ] **3.1.1** `api/matters.py` — `POST /matters`, `GET /matters`, `GET /matters/{id}`
- [ ] **3.1.2** `api/contracts.py` — `POST /contracts/upload` (file upload), `GET /contracts/{id}`, `GET /contracts/{id}/clauses`
- [ ] **3.1.3** `api/workflow.py` — `POST /workflow/start`, `GET /workflow/{run_id}/status`, `GET /workflow/{run_id}/state`
- [ ] **3.1.4** `api/review.py` — `POST /workflow/{run_id}/counsel-decision` (APPROVED/REJECTED + rationale)
- [ ] **3.1.5** `GET /workflow/{run_id}/report` — returns final report (blocked if not APPROVED)

### 3.2 — Pydantic Schemas

- [ ] **3.2.1** Request schemas: `MatterCreate`, `ContractUpload`, `CounselDecisionRequest`
- [ ] **3.2.2** Response schemas: `MatterResponse`, `ContractResponse`, `WorkflowStatusResponse`, `FinalReportResponse`
- [ ] **3.2.3** Schema-validate all LLM outputs before DB storage

### 3.3 — Persistence

- [ ] **3.3.1** Implement SQLAlchemy CRUD operations for all entities
- [ ] **3.3.2** Implement `AuditLog` write on every node transition
- [ ] **3.3.3** Alembic migration setup for future schema changes

### 3.4 — API Tests

- [ ] **3.4.1** Postman collection covering all endpoints
- [ ] **3.4.2** `test_api.py` with pytest-httpx covering happy path and error cases

**Exit Criteria:** Postman collection runs green; full workflow triggerable via API.

---

## Phase 4 — Frontend UI (Days 12–14)

**Goal:** Usable interface covering all required demonstration scenarios.

### 4.1 — Core Pages

- [ ] **4.1.1** **Matter Dashboard** — list matters, create new matter
- [ ] **4.1.2** **Contract Upload Page** — file drag-and-drop, upload progress
- [ ] **4.1.3** **Workflow Status Page** — real-time node status, spinner/progress
- [ ] **4.1.4** **Review Page (Counsel Gate)** — display clauses + evidence chunks + deviations; approve/reject form with rationale
- [ ] **4.1.5** **Report Page** — final evidence-linked report with clause, deviation, obligation, and citation display

### 4.2 — Key UI Requirements

- [ ] **4.2.1** Show retrieved evidence chunks with score, source, page, citation ref
- [ ] **4.2.2** Show validation outcome (PASS/FAIL + errors)
- [ ] **4.2.3** Show obligation uncertainty flags
- [ ] **4.2.4** Block report view until counsel decision is APPROVED
- [ ] **4.2.5** Display audit trail / node history

**Exit Criteria:** Can perform full demo (upload → process → review → approve → view report) end-to-end in browser.

---

## Phase 5 — Safety, Privacy & Human Control (Days 15–16)

**Evaluation Weight: 10%**

- [ ] **5.1** Add prompt injection guard: strip/escape untrusted document content before it reaches system prompt
- [ ] **5.2** Enforce matter isolation in vector store queries (assert `matter_id` namespace on all retrievals)
- [ ] **5.3** Implement synthetic data check: warn if real PII patterns detected in uploaded file
- [ ] **5.4** Confirm API keys are absent from all logs (log sanitization middleware)
- [ ] **5.5** Confirm Validation Node and Counsel Review Node cannot be skipped (integration test)
- [ ] **5.6** Add `NOT EVIDENCED` and `INSUFFICIENT EVIDENCE` flags visible in UI

---

## Phase 6 — Testing & Error Handling Polish (Day 17)

**Evaluation Weight: 10%**

- [ ] **6.1** `test_rag.py` — retrieval relevance test (correct chunks for clause type)
- [ ] **6.2** `test_graph.py` — missing evidence path (all chunks below threshold)
- [ ] **6.3** `test_graph.py` — invalid input (bad file type, oversized)
- [ ] **6.4** `test_graph.py` — model failure (mock LLM exception → manual review route)
- [ ] **6.5** `test_graph.py` — counsel review gate (assert report blocked without APPROVED)
- [ ] **6.6** `test_validation.py` — schema validation failure cases
- [ ] **6.7** Code coverage report (target ≥70% for backend)

---

## Phase 7 — Documentation & Demo (Day 18)

**Evaluation Weight: 5%**

- [ ] **7.1** Finalize `README.md` — setup, run, test, demo instructions
- [ ] **7.2** Finalize `architecture.md` — all diagrams accurate and up to date
- [ ] **7.3** Add RAG flow diagram (see `architecture.md §4`)
- [ ] **7.4** Add LangGraph flow diagram (see `architecture.md §3`)
- [ ] **7.5** Add DB schema diagram (see `architecture.md §5`)
- [ ] **7.6** Record/prepare demo script showing:
  - Uploaded contract and knowledge pack
  - Retrieved evidence chunks (with scores)
  - Node transitions (Secure Intake → ... → Counsel Review)
  - Validation outcome
  - Human approval gate
  - Final report with citations

---

## Phase 8 — Optional Stretch (Post-MVP)

Only after all mandatory acceptance criteria are met:

- [ ] **8.1** OCR support with Tesseract for scanned PDFs
- [ ] **8.2** DOCX support with Docling
- [ ] **8.3** Cross-contract comparison view
- [ ] **8.4** Calendar reminders for obligation due dates
- [ ] **8.5** Advanced clause taxonomy and reranking (hybrid search + BM25)
- [ ] **8.6** Production RBAC with JWT and role-enforcement middleware
- [ ] **8.7** Docker Compose deployment
- [ ] **8.8** RAGAS/DeepEval automated retrieval quality tests

---

## Development Timeline Summary

```mermaid
flowchart LR
    P0["Phase 0\nBootstrap\nDay 1"] --> P1
    P1["Phase 1\nRAG Pipeline\nDays 2–4\n⭐ 25%"] --> P2
    P2["Phase 2\nLangGraph\nDays 5–8\n⭐ 20%"] --> P3
    P3["Phase 3\nBackend API\nDays 9–11\n15%"] --> P4
    P4["Phase 4\nFrontend UI\nDays 12–14"] --> P5
    P5["Phase 5\nSafety\nDay 15–16\n10%"] --> P6
    P6["Phase 6\nTesting\nDay 17\n10%"] --> P7
    P7["Phase 7\nDocs + Demo\nDay 18\n5%"] --> P8
    P8["Phase 8\nStretch\nPost-MVP"]
```

---

## Dependency Map

```mermaid
flowchart TD
    DB["DB Schema\n(Phase 0)"] --> API["Backend API\n(Phase 3)"]
    RAG["RAG Pipeline\n(Phase 1)"] --> GRAPH["LangGraph Nodes\n(Phase 2)"]
    GRAPH --> API
    API --> UI["Frontend\n(Phase 4)"]
    RAG --> GRAPH
    GRAPH --> SAFE["Safety Controls\n(Phase 5)"]
    GRAPH --> TEST["Testing\n(Phase 6)"]
    API --> TEST
    UI --> TEST
    TEST --> DOCS["Docs + Demo\n(Phase 7)"]
```

---

## Critical Path

The **critical path** (must be unblocked):

```
Phase 0 (Bootstrap) → Phase 1 (RAG) → Phase 2 (LangGraph) → Phase 3 (API) → Phase 4 (UI)
```

Phases 5 (Safety) and 6 (Testing) can run partially in parallel with Phases 2–4.

---

## Acceptance Checklist (Final Gate)

Before declaring MVP complete, verify:

- [ ] Synthetic contract segmented; playbook evidence retrieved (top-3)
- [ ] Every deviation has contract text + playbook citation
- [ ] Every obligation includes party, owner, due date, notice, uncertainty flag
- [ ] Schema validation runs on all LLM outputs; dates/parties/amounts validated
- [ ] Workflow cannot generate report without `counsel_decision == APPROVED`
- [ ] Matter isolation verified: matter A chunks never appear in matter B results
- [ ] Invalid file types and model failures route to manual review path
- [ ] All 6 test categories pass (happy path, retrieval, missing evidence, invalid input, model failure, review gate)
- [ ] README covers setup, run, test, assumptions, and limitations
- [ ] Demo script covers: upload → retrieve → validate → counsel approve → final report

