# 📋 Contract Review & Obligation Management Agent

> **Evidence-Grounded, Human-Controlled RAG and Agentic AI**  
> Version 1.2 | BRD Edition: 16 November 2026

---

## Overview

The **Contract Review and Obligation Management Agent** is a guided AI legal assistant that:

- 📄 **Ingests** synthetic contracts (PDF / CSV / JSON)
- 🔍 **Retrieves** top-3 relevant chunks from approved legal playbooks via RAG (ChromaDB/FAISS)
- 🤖 **Processes** each contract through a predefined LangGraph agentic workflow
- ⚖️ **Identifies** clause deviations with evidence citations and playbook references
- 📌 **Extracts** obligations (party, owner, due date, renewal, notice details)
- 🔒 **Gates** every legal conclusion behind human counsel approval
- 📊 **Generates** a final evidence-linked report only after approval

---

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+ (for React frontend)
- Git

### 1. Clone & Setup

```bash
git clone <repo-url>
cd contract-review-agent
```

### 2. Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env        # Fill in your LLM API key and config
python db/init_db.py           # Initialize SQLite database
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

### 4. Load Knowledge Pack

```bash
.\venv\Scripts\python.exe -m backend.rag.indexer --source knowledge_pack/playbooks --matter-id GLOBAL_PLAYBOOK
```

This chunks, embeds, and indexes all approved playbook documents into the vector store.

### 5. Run the Application

```bash
# Backend (from project root)
.\venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# Frontend (from /frontend)
npm run dev
```

Access the app at **http://localhost:3000** and Swagger API docs at **http://127.0.0.1:8000/docs**.

---

## Environment Configuration

Copy `.env.example` to `.env` and set:

```env
# LLM Configuration
LLM_PROVIDER=openai          # or ollama, gemini
LLM_API_KEY=sk-...           # Never commit this value
LLM_MODEL=gpt-4o-mini

# Embedding
EMBEDDING_MODEL=all-MiniLM-L6-v2

# Vector Store
VECTOR_STORE=chromadb        # or faiss
CHROMA_PERSIST_PATH=./chroma_db

# Database
DATABASE_URL=sqlite:///./contract_review.db

# Security
SECRET_KEY=your-secret-key-here
```

> [!CAUTION]
> API keys must **never** appear in source code, logs, screenshots, or the UI. Always use `.env` and ensure `.env` is in `.gitignore`.

---

## Project Structure

```
contract-review-agent/
├── frontend/              # React UI
├── backend/
│   ├── main.py            # FastAPI entrypoint
│   ├── api/               # REST route handlers
│   ├── graph/             # LangGraph nodes + state
│   ├── rag/               # RAG pipeline components
│   ├── models/            # SQLAlchemy ORM
│   ├── schemas/           # Pydantic schemas
│   └── tests/             # Pytest test suite
├── knowledge_pack/        # Approved playbooks (PDF/JSON)
├── data/                  # Synthetic test contracts (3–5 cases)
├── .env.example
├── requirements.txt
├── architecture.md        # Full architecture document
└── plan_to_develop.md     # Phased development plan
```

---

## Workflow

The system executes a **predefined, non-self-modifying LangGraph state graph**:

```
Secure Intake → Clause Segmentation → Legal Retrieval → Deviation Analysis
     → Obligation Extraction → Validation → [Counsel Review] → Reporting
```

> [!IMPORTANT]
> The graph **cannot skip** the Validation Node or the Counsel Review Node. All legal conclusions require explicit human approval.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React (or HTML/CSS/JS) |
| Backend | Python 3.11+ + FastAPI |
| Agentic AI | LangGraph |
| RAG | Sentence Transformers + ChromaDB/FAISS |
| Document Processing | PyMuPDF + pandas |
| LLM | OpenAI / Ollama / Gemini (configurable) |
| Database | SQLite (dev) / PostgreSQL (prod) |
| Testing | Pytest + Postman |

---

## Key Business Rules

1. Every material recommendation **must** include retrieved evidence and source metadata.
2. Missing evidence **must not** be converted into a factual claim — flag as `NOT EVIDENCED`.
3. Model output **must** be schema-validated before storage or display.
4. Untrusted document content **cannot** modify system instructions or workflow rules.
5. The graph **cannot** bypass mandatory validation or human-review nodes.
6. API keys **must** remain in backend environment variables.
7. Only synthetic or explicitly approved data may be used.

---

## Core Data Entities

| Entity | Purpose |
|---|---|
| **User** | Identity and role (Admin, Counsel, Business User) |
| **Matter** | Legal engagement scoping contracts; isolates data between matters |
| **Contract** | Synthetic contract under review |
| **Clause** | Segmented clause with type and source text |
| **Playbook Rule** | Versioned, approved benchmark for a clause type |
| **Retrieved Evidence** | Top-3 chunks with score, source, citation |
| **Deviation** | Clause vs. playbook difference with citations and status |
| **Obligation** | Extracted obligation with party, owner, due date, uncertainty flag |
| **Counsel Decision** | Approval/rejection with rationale and reviewer identity |
| **Audit Log** | Full record of node transitions, evidence, and decisions |

---

## Running Tests

```bash
.\venv\Scripts\python.exe -m pytest backend/tests/ --cov=backend --cov-report=term-missing -v
```

**Test coverage (50 tests, 88% backend coverage):**
- ✅ Happy path (full 8-node workflow end-to-end + report export)
- ✅ Retrieval relevance & matter isolation (`test_rag.py`)
- ✅ Missing evidence handling (`NOT_EVIDENCED` flag)
- ✅ Invalid input (bad file type `400`, oversized file)
- ✅ Model failure (LLM API error → `MANUAL_REVIEW` route)
- ✅ Counsel review gate (`403` report blocked without `APPROVED`)
- ✅ Safety, PII detection, prompt-injection sanitization & secret redaction (`test_safety.py`)
- ✅ Deterministic schema & citation validation (`test_validation.py`)

---

## Assumptions & Limitations (MVP)

### Assumptions
- Only **synthetic contracts** and **approved knowledge-pack playbooks** are used; no real client PII is processed.
- Playbooks are pre-indexed into `GLOBAL_PLAYBOOK` (or a matter-specific namespace) before running reviews.
- An external LLM key (`LLM_PROVIDER=gemini` or `openai`) is configured in the project-root `.env` for live AI analysis; unit/integration tests use deterministic mocks.

### Limitations
- **Text-based PDFs, CSV, and JSON only:** Scanned PDFs requiring OCR and `.docx` files are out of scope for MVP (Phase 8 stretch).
- **In-memory LangGraph checkpointer:** Uses `MemorySaver` for human-in-the-loop `interrupt()`/resume; restarting the backend clears in-flight paused threads (production would use `PostgresSaver` / `SqliteSaver`).
- **Single fixed embedding model (`all-MiniLM-L6-v2`):** Hybrid BM25 + cross-encoder reranking is deferred to Phase 8.
- **Role-based auth:** MVP uses synthetic user IDs (`user-counsel-1`, etc.) without JWT/SSO enforcement.

---

## Non-Functional Requirements

| Area | Requirement |
|---|---|
| **Performance** | Complete local test case within 60 seconds (excl. API throttling) |
| **Security** | Validate file types/sizes; protect secrets; least-privilege access |
| **Privacy** | Synthetic data only; mask/exclude sensitive attributes |
| **Reliability** | Handle invalid input and model failures without crashing |
| **Explainability** | Display evidence, source, validation outcome, and human decision |
| **Maintainability** | Modular nodes, typed state, README, and basic unit/API tests |

---

## Evaluation Criteria

| Evaluation Area | Weight |
|---|---|
| RAG Pipeline and Evidence Retrieval | 25% |
| Agentic AI using LangGraph | 20% |
| Core Functional Workflow | 15% |
| Evidence-Grounded Domain Output | 15% |
| Safety, Privacy, and Human Control | 10% |
| Testing and Error Handling | 10% |
| Documentation and Demonstration | 5% |
| **Total** | **100%** |

---

## Acceptance Criteria

- [ ] System segments the supplied synthetic contract and retrieves approved playbook evidence for selected clauses.
- [ ] Every deviation and obligation includes contract text and playbook citation.
- [ ] Dates, parties, and amounts are schema-validated; uncertain values are flagged.
- [ ] Workflow cannot publish legal conclusions without Counsel Review approval.
- [ ] No content from one matter is retrieved for another (matter isolation).
- [ ] Unsupported files and model failures route to manual review.

---

## Optional Stretch Features

- 📄 OCR and DOCX support (Tesseract / Docling)
- 🔁 Cross-contract comparison
- 📅 Calendar reminders for obligations
- 🏷️ Advanced clause taxonomy and reranking
- 🔐 Production RBAC and monitoring

---

## Implementation Boundaries (MVP)

- One fixed embedding model and one vector store.
- Simple chunking: 500–800 characters with 50–100 character overlap.
- Retrieve **top 3 chunks** per query.
- Predefined LangGraph — not self-modifying or dynamically created.
- Synthetic data and prepared knowledge pack only.

---

## Authors

| Version | Author / Reviewer | Date |
|---|---|---|
| 1.0 | Prasanna B | 11-Nov-2026 |
| 1.1 | Pankaja Alappanavar | 16-Nov-2026 |
| 1.2 | G Srinivas (review) | 16-Nov-2026 |

