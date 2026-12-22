# 🚀 Run Guide, Tech Stack & Process Workflow

> **Contract Review & Obligation Management Agent** (v1.2 MVP)

---

## 1. Environment Setup (`.env`)

Create a `.env` file in the **project root** (`Contract_Review_obligation\.env` — **not** inside `venv/`):

```env
LLM_PROVIDER=gemini
LLM_API_KEY=your-actual-gemini-api-key
LLM_MODEL=gemini-3.8-flash

EMBEDDING_MODEL=all-MiniLM-L6-v2
VECTOR_STORE=chromadb
CHROMA_PERSIST_PATH=./chroma_db
DATABASE_URL=sqlite:///./contract_review.db

RAG_CHUNK_SIZE=700
RAG_CHUNK_OVERLAP=75
RAG_TOP_K=3
RAG_EVIDENCE_THRESHOLD=0.35

SECRET_KEY=change-me-in-production
```

> [!IMPORTANT]
> Both `backend/core/config.py` (`pydantic-settings`) and `backend/graph/llm.py` (`python-dotenv`) read `.env` from the **project root** where you run `uvicorn`.

---

## 2. How to Run Backend & Frontend

### Step 1 — Index the Approved Playbook (one-time)
From the project root (`c:\Users\user\OneDrive\Desktop\Contract_Review_obligation`):

```powershell
.\venv\Scripts\python.exe -m backend.rag.indexer --source knowledge_pack/playbooks --matter-id GLOBAL_PLAYBOOK
```

### Step 2 — Start the Backend Server (Terminal 1)
From the project root:

```powershell
.\venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

- **API Base:** `http://127.0.0.1:8000/api/v1`
- **Swagger / OpenAPI Docs:** `http://127.0.0.1:8000/docs`
- **Health Probe:** `http://127.0.0.1:8000/health`

### Step 3 — Start the Frontend Dev Server (Terminal 2)
From `frontend/`:

```powershell
cd frontend
npm run dev
```

- **Web UI:** `http://localhost:3000`
- Vite automatically proxies `/api/*` and `/health` requests to `http://127.0.0.1:8000`.

### Step 4 — Run Automated Tests (Optional)
From the project root:

```powershell
.\venv\Scripts\python.exe -m pytest backend/tests/ -v --tb=short
```

---

## 3. Technology Stack Used

### Frontend (`frontend/`)
| Component | Technology | Purpose |
|---|---|---|
| UI Framework | **React 18** | Component-based SPA (`App.jsx`, `MatterSidebar`, `ContractUpload`, `WorkflowStepper`, `CounselReviewGate`, `ReportViewer`) |
| Build Tool & Dev Server | **Vite 5** | Fast HMR dev server on port `3000` and `/api` proxy to FastAPI |
| Styling | **Custom CSS3** (`styles.css`) | Responsive grid layout, status badges, stepper, and evidence cards |
| API Client | **Fetch API** (`src/api.js`) | Typed wrapper around `/api/v1` REST endpoints |

### Backend (`backend/`)
| Layer | Technology | Purpose |
|---|---|---|
| Runtime & Web Framework | **Python 3.11 + FastAPI** | Versioned REST API (`/api/v1`), OpenAPI docs, `X-Request-ID` & timing middleware, standardized `ErrorResponse` |
| ASGI Server | **Uvicorn** | Serves FastAPI app on port `8000` |
| Agentic Workflow | **LangGraph (`StateGraph`)** | Predefined 8-node state machine with conditional exception routing and `MemorySaver` checkpointer |
| Human-in-the-Loop | **LangGraph `interrupt` / `Command`** | Pauses execution at Counsel Review Node until `APPROVED` or `REJECTED` |
| LLM Integration | **LangChain (`langchain-google-genai` / `langchain-openai`)** | Structured JSON calls for segmentation, deviation analysis, and obligation extraction |
| RAG Embeddings | **Sentence Transformers (`all-MiniLM-L6-v2`)** | 384-dim L2-normalized local embeddings |
| Vector Store | **ChromaDB** (default) / **FAISS** (optional) | Top-3 cosine similarity retrieval with `matter_id` namespace isolation |
| Document Processing | **PyMuPDF (`fitz`) + pandas** | Text-based PDF, CSV, and JSON ingestion + 500–800 char sliding-window chunking |
| Relational Persistence | **SQLAlchemy 2.0 + SQLite** | Persists Matters, Contracts, Clauses, Evidence, Deviations, Obligations, Counsel Decisions, Validation Results, and Audit Logs |
| Validation & Config | **Pydantic v2 + pydantic-settings** | Strict request/response DTO validation and `.env` configuration |
| Testing | **Pytest + FastAPI TestClient** | 34 unit & integration tests across RAG, LangGraph, and REST API |

---

## 4. End-to-End Process Workflow

```mermaid
flowchart TD
    U["1. User opens UI (localhost:3000)"] --> M["2. Create or Select a Matter\nPOST /api/v1/matters"]
    M --> UP["3. Upload Contract (.pdf/.csv/.json)\nPOST /api/v1/contracts/upload"]
    UP --> ST["4. Click 'Run Review'\nPOST /api/v1/workflow/start"]

    ST --> N1["Node 1: Secure Intake\nValidate file, sanitize prompt injections"]
    N1 -->|Invalid| MR["Manual Review Path"]
    N1 -->|Valid| N2["Node 2: Clause Segmentation\nExtract clause_type + exact source_text"]
    N2 --> N3["Node 3: Legal Retrieval (RAG)\nTop-3 playbook chunks from ChromaDB"]
    N3 --> N4["Node 4: Deviation Analysis (LLM)\nCompare clause vs playbook + citations"]
    N4 --> N5["Node 5: Obligation Extraction (LLM)\nExtract party, owner, dates, UNCERTAIN flags"]
    N5 --> N6["Node 6: Validation (Deterministic)\nCheck dates, amounts, citations, no secrets"]

    N6 -->|FAIL| MR
    N6 -->|PASS| N7["Node 7: Counsel Review Gate\n🔴 LangGraph interrupt() — Status: AWAITING_REVIEW"]

    N7 -->|"Counsel clicks REJECTED\nPOST .../counsel-decision"| REJ["Status: REJECTED\nReport stays locked (HTTP 403)"]
    N7 -->|"Counsel clicks APPROVED\nPOST .../counsel-decision"| N8["Node 8: Reporting Node\nGenerate evidence-linked final report"]
    N8 --> RPT["5. View & Export Final Report\nGET /api/v1/workflow/{run_id}/report"]
```

### Step-by-Step in the UI
1. **Create a Matter** in the left sidebar (e.g., *"Acme MSA Review"*).
2. **Upload a Contract** (e.g., `data/synthetic_cases/contract_synth_001.json` or `contract_synth_002.csv`).
3. **Click `Run Review`** — the backend runs Nodes 1–6 and pauses at **Counsel Review Node** (`AWAITING_REVIEW`).
4. **Inspect Evidence & Obligations** — review the top-3 retrieved playbook chunks (with similarity scores), deviations, and `UNCERTAIN` obligation flags.
5. **Approve or Reject** — enter a rationale and click **Approve & Generate Report** (or **Reject Contract Review**).
6. **View / Export Report** — once approved, the **Final Evidence-Linked Report** unlocks with KPIs, counsel approval stamp, and JSON export.
