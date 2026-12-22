# 📘 Project Implementation, Technical Architecture & Deployment Readiness

> **Contract Review & Obligation Management Agent** (v1.2 MVP)

---

## 1. End-to-End Implementation Workflow

```mermaid
flowchart LR
    UI["React + Vite UI\n(localhost:3000)"] -->|REST + FormData| API["FastAPI /api/v1\n(127.0.0.1:8000)"]
    API --> SVC["Workflow Service\n(workflow_service.py)"]
    SVC -->|invoke / resume| LG["LangGraph StateGraph\n(8 Nodes + Manual Review)"]
    LG -->|Top-3 Query| RAG["RAG Engine\n(PyMuPDF + MiniLM + ChromaDB)"]
    LG -->|Batched JSON Prompts| LLM["LLM Client\n(Groq / Gemini / OpenAI)"]
    SVC -->|Persist State & Audit| DB["SQLAlchemy 2.0\n(SQLite / PostgreSQL)"]
```

### Runtime Lifecycle (Step-by-Step)
1. **Playbook Indexing (Offline / Setup):** `backend/rag/indexer.py` loads approved playbooks (`knowledge_pack/playbooks/`), chunks text (`500–800` chars, `50–100` overlap), embeds with `all-MiniLM-L6-v2` (384-dim L2-normalized), and upserts into ChromaDB under namespace `matter-GLOBAL-PLAYBOOK`.
2. **Matter & Contract Creation:** User creates a `Matter` (`POST /api/v1/matters`) and uploads a `.pdf`, `.csv`, or `.json` contract (`POST /api/v1/contracts/upload`). FastAPI validates file extension and size (≤20 MB), saves to `./uploads/`, and creates a `Contract` row.
3. **Workflow Execution (`POST /api/v1/workflow/start`):**
   - `workflow_service.py` creates a `WorkflowRun` with a unique `thread_id` and invokes the compiled LangGraph `StateGraph`:
     1. **Secure Intake Node:** Loads file text, sanitizes prompt-injection directives (`[REDACTED_UNTRUSTED_DIRECTIVE]`), and scans for non-synthetic PII. Invalid files route to `Manual Review Path`.
     2. **Clause Segmentation Node:** Preserves pre-structured JSON/CSV clauses or splits text locally via legal heading regex (`0` LLM calls); falls back to LLM only for unstructured prose.
     3. **Legal Retrieval Node:** Queries ChromaDB (`GLOBAL_PLAYBOOK` namespace) for the **top-3** chunks per clause, attaches similarity scores and formatted citations, and flags `< 0.35` matches as `NOT_EVIDENCED`.
     4. **Deviation Analysis Node:** Sends all evidenced clauses + their top-3 evidence chunks in **1 batched LLM call** (`deviation_analysis.py`) returning structured `COMPLIANT` / `DEVIATION` findings with both contract and playbook citations. `NOT_EVIDENCED` clauses bypass the LLM.
     5. **Obligation Extraction Node:** Makes **1 LLM call** to extract `party`, `owner`, `due_date`, `renewal_terms`, `notice_details`, and `amount`, labeling missing/ambiguous fields as `UNCERTAIN`.
     6. **Validation Node:** Deterministic (no-LLM) checks on dates (`YYYY-MM-DD` or `UNCERTAIN`), amounts, required citations, and secret-leakage patterns. Any failure routes to `Manual Review Path`.
     7. **Counsel Review Node:** Calls LangGraph `interrupt(review_payload)` to pause execution with status `AWAITING_REVIEW`. All clauses, evidence, deviations, obligations, validation results, and audit logs are persisted to SQLite.
4. **Human-in-the-Loop Gate (`POST /api/v1/workflow/{run_id}/counsel-decision`):**
   - Authorized counsel reviews the evidence in the UI and submits `APPROVED` or `REJECTED` + rationale.
   - `workflow_service.py` resumes the paused graph via `Command(resume=...)`.
   - If **`APPROVED`**, **Node 8 (Reporting Node)** generates `final_report`, stores it in `workflow_runs.final_report_json`, and sets status to `COMPLETED`.
   - If **`REJECTED`**, the graph terminates without running Reporting Node, and `GET /api/v1/workflow/{run_id}/report` remains blocked (`403 Forbidden`).

---

## 2. Technical Module Breakdown

### 2.1 RAG Pipeline (`backend/rag/`)
| File | Responsibility | Key Technical Details |
|---|---|---|
| `loader.py` | Document ingestion | `PyMuPDF` (`fitz`) for PDFs, `pandas` for CSV, `json` for JSON; 20 MB & extension allowlist |
| `chunker.py` | Sliding-window chunking | Sentence-aware split clamped to 500–800 chars, 50–100 char overlap, provenance metadata |
| `embedder.py` | Vector embeddings | Singleton `SentenceTransformer("all-MiniLM-L6-v2")`, 384-dim, normalized for cosine similarity |
| `vector_store.py` | Vector DB abstraction | ChromaDB (default) & FAISS (optional); enforces non-empty `matter_id` namespace isolation |
| `retriever.py` | Top-3 retrieval & grounding | Formats `[n] Source: ..., p...., Score: ...`, classifies `EVIDENCED` / `INSUFFICIENT_EVIDENCE` / `NOT_EVIDENCED` |
| `indexer.py` | Batch indexing CLI | `python -m backend.rag.indexer --source ... --matter-id ...` |

### 2.2 Agentic AI (`backend/graph/`)
| File | Responsibility | Key Technical Details |
|---|---|---|
| `state.py` | Shared graph state | `ContractReviewState` `TypedDict` passed across all nodes |
| `llm.py` | Multi-provider LLM client | Supports `groq` (`openai/gpt-oss-20b`, `max_tokens=4096`), `gemini` (`gemini-3.5-flash-lite`), `openai` (`gpt-4o-mini`); exponential backoff on `503`/`429`; thinking-block & JSON fence extraction |
| `graph.py` | Predefined `StateGraph` | Compiles 8 mandatory nodes + `manual_review` with conditional edges and `MemorySaver` checkpointer |
| `nodes/*.py` | Node implementations | Modular single-responsibility functions returning partial state dicts |

### 2.3 Backend API & Persistence (`backend/`)
| Layer | Files | Key Technical Details |
|---|---|---|
| Config & Security | `core/config.py`, `core/security.py` | `pydantic-settings` `.env` loader; `loguru` secret-redaction patcher; PII detector; injection sanitizer |
| ORM & DB | `db/database.py`, `db/init_db.py`, `models/db_models.py` | SQLAlchemy 2.0 declarative models for all 13 entities (`User`, `Matter`, `Contract`, `Clause`, `PlaybookRule`, `KnowledgeDocument`, `WorkflowRun`, `RetrievedEvidence`, `Deviation`, `Obligation`, `CounselDecision`, `ValidationResult`, `AuditLog`) |
| Schemas & Services | `schemas/api_schemas.py`, `services/workflow_service.py` | Pydantic v2 DTOs, `ErrorResponse` envelope, graph lifecycle & audit persistence |
| REST API | `main.py`, `api/{matters,contracts,workflow,review}.py` | `/api/v1` versioned endpoints, `X-Request-ID` & `X-Process-Time-Ms` middleware, `/health` & `/ready` probes |

### 2.4 Frontend (`frontend/src/`)
- **React 18 + Vite 5** SPA (`App.jsx`, `api.js`, `styles.css`) with `/api` proxy to FastAPI.
- 5 UI components: `MatterSidebar.jsx`, `ContractUpload.jsx`, `WorkflowStepper.jsx`, `CounselReviewGate.jsx`, `ReportViewer.jsx`.

---

## 3. What Is Missing for Developer & Production Environments

### 3.1 Missing for Developer Environments
| Gap | Current State (MVP) | What Should Be Added |
|---|---|---|
| **Containerization** | Local `venv` + `npm run dev` | `Dockerfile` (backend & frontend) + `docker-compose.yml` for one-command startup |
| **DB Migrations** | `Base.metadata.create_all()` on startup | Initialized **Alembic** migration scripts (`alembic init` + versioned migrations) |
| **Code Quality & CI** | Manual `pytest` runs | GitHub Actions CI workflow + `ruff` / `mypy` / `eslint` + `pre-commit` hooks |
| **Auto Playbook Bootstrap** | Manual `indexer` CLI command | Startup check or seed script that indexes `knowledge_pack/` automatically if empty |

### 3.2 Missing for Production Deployment
| Gap | Current State (MVP) | Production Requirement |
|---|---|---|
| **Authentication & RBAC** | Client passes `reviewer_id` string; no login | **OAuth2 / OIDC / JWT** authentication + role-based middleware (`counsel` vs `business_user` vs `admin`) |
| **Persistent LangGraph Checkpointer** | `MemorySaver()` (lost on restart; single-process only) | **`PostgresSaver`** (or Redis/SQLite checkpointer) so `AWAITING_REVIEW` runs survive restarts and scale horizontally |
| **Production Database** | Local SQLite (`contract_review.db`) | Managed **PostgreSQL** with connection pooling and automated backups |
| **Scalable Vector Store** | Local `./chroma_db` folder | Hosted **Chroma server**, **Qdrant**, or **pgvector** inside PostgreSQL |
| **Object Storage for Uploads** | Local `./uploads/` directory | **S3 / Azure Blob / GCS** with virus/malware scanning and signed URLs |
| **Async Background Workers** | `POST /workflow/start` runs LLM calls synchronously in HTTP request | **Celery / ARQ + Redis** task queue so long contracts don't hit HTTP timeouts |
| **HTTPS, Rate Limiting & CORS** | HTTP localhost + dev CORS | TLS/HTTPS reverse proxy (Nginx/Traefik/Cloud LB), per-user rate limiting (`slowapi`), strict CORS origins |
| **Observability & LLM Monitoring** | `loguru` console logs + DB `AuditLog` | Structured JSON logs, **OpenTelemetry / Prometheus / Grafana** metrics, and LLM latency/token/error alerting |
| **Document Format Coverage** | Text-based PDF, CSV, JSON only | **Tesseract OCR** (scanned PDFs) and **Docling / python-docx** (`.docx` files) |
