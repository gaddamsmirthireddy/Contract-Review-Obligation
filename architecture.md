# 🏗️ Architecture — Contract Review & Obligation Management Agent

> **Version 1.2** | Evidence-Grounded, Human-Controlled RAG and Agentic AI

---

## Table of Contents
1. [High-Level Architecture Overview](#1-high-level-architecture-overview)
2. [Layer Breakdown](#2-layer-breakdown)
3. [LangGraph Agentic AI Workflow](#3-langgraph-agentic-ai-workflow)
4. [RAG Pipeline](#4-rag-pipeline)
5. [Data Model](#5-data-model)
6. [Technology Stack](#6-technology-stack)
7. [Security & Governance Controls](#7-security--governance-controls)
8. [Directory Structure](#8-directory-structure)
9. [System Flow Diagram](#9-system-flow-diagram)

---

## 1. High-Level Architecture Overview

The system is a **multi-layer, evidence-grounded AI legal assistant** composed of four primary tiers:

```
┌─────────────────────────────────────────────────────────────────────┐
│                        USER / BROWSER                               │
│                   React / HTML+JS Frontend                          │
└───────────────────────────┬─────────────────────────────────────────┘
                            │  REST (HTTP/JSON)
┌───────────────────────────▼─────────────────────────────────────────┐
│                     FastAPI Backend (Python 3.11+)                   │
│   Routes ─ Auth ─ File Upload ─ Matter/Contract CRUD ─ Workflow API │
└───┬──────────────────────────────────────────┬────────────────────┬─┘
    │                                          │                    │
┌───▼──────────┐  ┌───────────────────────┐  ┌▼───────────────────┐│
│  LangGraph   │  │      RAG Engine        │  │  Persistence Layer ││
│ State Graph  │  │  (Chunking+Embed+FAISS)│  │  SQLite/PostgreSQL ││
│  (8 Nodes)   │  │                        │  │  + ChromaDB/FAISS  ││
└──────────────┘  └───────────────────────┘  └────────────────────┘│
    │                        │                                       │
┌───▼────────────────────────▼───────────────────────────────────────┘
│              External / Model Layer                                  │
│  LLM API (OpenAI / Ollama / Gemini) ─ Sentence Transformers Embeds  │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 2. Layer Breakdown

### 2.1 Frontend Layer
| Concern | Implementation |
|---|---|
| Framework | React (or plain HTML/CSS/JS) |
| Optional Enhancement | TypeScript + Material UI |
| Responsibilities | File upload, matter/contract display, evidence citations panel, counsel review gate UI, final report viewer |
| Communication | REST calls to FastAPI backend |

### 2.2 Backend Layer
| Concern | Implementation |
|---|---|
| Framework | FastAPI (Python 3.11+) |
| Responsibilities | File ingestion, API routing, workflow orchestration dispatch, session management |
| Auth | Role-based (Admin, Business User, Counsel, Compliance Reviewer) |
| Background Workers | Optional async Celery/ARQ workers for long-running processing |

### 2.3 Agentic AI Layer (LangGraph)
A **predefined, non-self-modifying** state graph with 8 mandatory nodes. All nodes share a **typed State object** passed through the graph.

> See §3 for full node details.

### 2.4 RAG Layer
Evidence retrieval backed by vector search over approved playbook knowledge.

> See §4 for full RAG pipeline details.

### 2.5 Persistence Layer
| Store | Technology | Contents |
|---|---|---|
| Relational DB | SQLite (dev) / PostgreSQL (prod) | Users, Matters, Contracts, Clauses, Deviations, Obligations, Counsel Decisions, Audit Logs |
| Vector Store | ChromaDB **or** FAISS | Playbook embeddings, chunk metadata, retrieval scores |
| File Storage | Local filesystem | Uploaded PDF / CSV / JSON source files |

---

## 3. LangGraph Agentic AI Workflow

### Node Sequence (End-to-End)

```
Secure Intake Node
       │
       ▼
Clause Segmentation Node
       │
       ▼
Legal Retrieval Node
       │
       ▼
Deviation Analysis Node
       │
       ▼
Obligation Extraction Node
       │
       ▼
Validation Node
       │
   ┌───▼────┐
   │ PASS?  │──No──► Manual Review / Exception Path
   └───┬────┘
       │ Yes
       ▼
Counsel Review Node   ◄── Human-in-the-Loop INTERRUPT
       │
   ┌───▼─────┐
   │Approved?│──No──► Rejection / Re-route
   └───┬─────┘
       │ Yes
       ▼
Reporting Node  →  Final Evidence-Linked Report
```

### Node Responsibilities

| Node | Key Responsibilities |
|---|---|
| **Secure Intake Node** | Validate file type/size, parse PDF/CSV/JSON, initialize shared state, route to next permitted node |
| **Clause Segmentation Node** | Identify and extract clause types with exact source text; update state |
| **Legal Retrieval Node** | Query vector store for top-3 approved playbook chunks per clause; attach source metadata and citation scores |
| **Deviation Analysis Node** | Compare each clause against retrieved playbook benchmark; flag deviations with both contract and playbook citations |
| **Obligation Extraction Node** | Extract party, owner, due date, renewal, notice details; flag uncertain/missing values as `UNCERTAIN` (never invent) |
| **Validation Node** | Apply deterministic schema checks, safety policy checks, and output format validation; block non-conforming state from proceeding |
| **Counsel Review Node** | PAUSE graph execution; expose review package to authorized legal counsel; await approval/rejection + rationale |
| **Reporting Node** | Generate final evidence-linked report only after counsel approval; include all citations, deviations, obligations, and decision audit |

### Shared State Schema (TypedDict)

```python
class ContractReviewState(TypedDict):
    # Input
    matter_id: str
    contract_id: str
    raw_text: str
    source_file: str

    # RAG
    knowledge_references: list[str]
    retrieved_chunks: list[dict]       # {text, score, source, citation}
    vector_index_metadata: dict

    # Agent Outputs
    clauses: list[dict]
    deviations: list[dict]
    obligations: list[dict]

    # Control
    validation_status: str             # PASS | FAIL | ERROR
    validation_errors: list[str]
    workflow_status: str               # IN_PROGRESS | AWAITING_REVIEW | APPROVED | REJECTED | ERROR
    node_history: list[str]

    # Human Review
    counsel_decision: str | None       # APPROVED | REJECTED
    counsel_rationale: str | None
    counsel_reviewer_id: str | None
    reviewed_at: str | None

    # Output
    final_report: dict | None
    error_message: str | None
```

---

## 4. RAG Pipeline

```
Knowledge Pack (PDF/JSON Playbooks)
           │
           ▼
  Document Loading (PyMuPDF + pandas)
           │
           ▼
  Text Chunking
  ┌─────────────────────────────┐
  │  500–800 chars per chunk    │
  │  50–100 char overlap        │
  └─────────────────────────────┘
           │
           ▼
  Embedding Generation
  ┌─────────────────────────────────────────┐
  │ Sentence Transformers (e.g. all-MiniLM) │
  │  or approved Embedding API              │
  └─────────────────────────────────────────┘
           │
           ▼
  Vector Index Storage (ChromaDB / FAISS)
  Metadata: {source, page, clause_type, version}
           │
           ▼
  At Query Time:
  ┌──────────────────────────────────────────────┐
  │  Input: clause text from contract            │
  │  Embed query → cosine similarity search      │
  │  Retrieve top-3 chunks                       │
  │  Attach: score, source, page, citation ref   │
  └──────────────────────────────────────────────┘
           │
           ▼
  Evidence-Grounded LLM Prompt
  (Clause + Retrieved Evidence → Deviation/Obligation analysis)
           │
           ▼
  NOT EVIDENCED / INSUFFICIENT EVIDENCE handling
  (if top-3 score below threshold → flag for manual review)
```

---

## 5. Data Model

```mermaid
erDiagram
    USER {
        string id PK
        string name
        string role
        string email
    }
    MATTER {
        string id PK
        string name
        string description
        string created_by FK
    }
    CONTRACT {
        string id PK
        string matter_id FK
        string file_path
        string parties
        date effective_date
        date expiry_date
        string status
    }
    CLAUSE {
        string id PK
        string contract_id FK
        string clause_type
        string source_text
        int page_number
    }
    PLAYBOOK_RULE {
        string id PK
        string clause_type
        string rule_text
        string version
        date approved_date
    }
    RETRIEVED_EVIDENCE {
        string id PK
        string clause_id FK
        string playbook_rule_id FK
        float score
        string source
        string citation
    }
    DEVIATION {
        string id PK
        string clause_id FK
        string playbook_rule_id FK
        string description
        string status
        string contract_citation
        string playbook_citation
    }
    OBLIGATION {
        string id PK
        string clause_id FK
        string party
        string owner
        date due_date
        string renewal_terms
        string notice_details
        bool uncertain
    }
    COUNSEL_DECISION {
        string id PK
        string matter_id FK
        string reviewer_id FK
        string decision
        string rationale
        datetime reviewed_at
    }
    KNOWLEDGE_DOCUMENT {
        string id PK
        string title
        string file_path
        string version
        string vector_index_ref
    }
    WORKFLOW_RUN {
        string id PK
        string matter_id FK
        string status
        string node_history
        string model_config
        datetime started_at
        datetime completed_at
    }
    VALIDATION_RESULT {
        string id PK
        string workflow_run_id FK
        string node_name
        string status
        string errors
    }
    AUDIT_LOG {
        string id PK
        string workflow_run_id FK
        string event_type
        string description
        string actor_id
        datetime timestamp
    }

    USER ||--o{ MATTER : creates
    MATTER ||--o{ CONTRACT : contains
    CONTRACT ||--o{ CLAUSE : has
    CLAUSE ||--o{ RETRIEVED_EVIDENCE : retrieves
    CLAUSE ||--o{ DEVIATION : generates
    CLAUSE ||--o{ OBLIGATION : yields
    PLAYBOOK_RULE ||--o{ RETRIEVED_EVIDENCE : matched_by
    PLAYBOOK_RULE ||--o{ DEVIATION : benchmarks
    MATTER ||--o{ COUNSEL_DECISION : receives
    MATTER ||--o{ WORKFLOW_RUN : runs
    WORKFLOW_RUN ||--o{ VALIDATION_RESULT : produces
    WORKFLOW_RUN ||--o{ AUDIT_LOG : logs
```

---

## 6. Technology Stack

| Layer | Mandatory Choice | Optional Extension |
|---|---|---|
| **Frontend** | React or HTML/CSS/JavaScript | TypeScript + Material UI |
| **Backend** | Python 3.11+ + FastAPI | Background workers (ARQ/Celery) |
| **Database** | SQLite (dev) / PostgreSQL (prod) | Production PostgreSQL with connection pooling |
| **Document Processing** | PyMuPDF + pandas | Docling or Tesseract OCR |
| **LLM** | One approved hosted or local model | Multiple-model routing |
| **Embeddings** | Sentence Transformers or approved API | Embedding comparison / fine-tuning |
| **Vector Store** | ChromaDB **or** FAISS | Qdrant or pgvector |
| **RAG** | Chunking, embeddings, indexing, top-3 retrieval, citations | Hybrid search + reranking |
| **Agentic AI** | LangGraph state graph + human interrupt | Autonomous planning (not in MVP) |
| **Testing** | Pytest + Postman | RAGAS/DeepEval, load testing |
| **Deployment** | Local execution | Docker, CI/CD, cloud |

---

## 7. Security & Governance Controls

| Control | Implementation |
|---|---|
| **API Key Protection** | Backend `.env` only; never logged, never in frontend, never in screenshots |
| **File Validation** | Type allowlist (PDF, CSV, JSON) + size limits at intake |
| **Prompt Injection Guard** | Untrusted document content cannot modify system instructions or graph rules |
| **Mandatory Validation Gate** | Graph cannot skip `Validation Node` or `Counsel Review Node` |
| **Matter Isolation** | Vector store namespace per `matter_id`; no cross-matter retrieval |
| **Synthetic Data Only** | No real PII; mask/exclude sensitive attributes |
| **Least-Privilege Access** | Role-based: Admin, Business User, Legal Counsel, Compliance Reviewer |
| **Audit Trail** | Every node transition, evidence chunk, and human decision logged with actor + timestamp |

---

## 8. Directory Structure

```
contract-review-agent/
├── frontend/
│   ├── src/
│   │   ├── components/       # ContractUpload, ClauseList, DeviationPanel, ObligationTable, CounselReviewGate, ReportViewer
│   │   ├── pages/            # MatterDashboard, ContractDetail, ReviewPage, ReportPage
│   │   └── App.jsx
│   └── package.json
│
├── backend/
│   ├── main.py               # FastAPI app entrypoint
│   ├── api/
│   │   ├── matters.py
│   │   ├── contracts.py
│   │   ├── workflow.py
│   │   └── review.py
│   ├── core/
│   │   ├── config.py         # Pydantic Settings (.env)
│   │   └── security.py       # Log secret redaction, PII guard, injection sanitizer
│   ├── services/
│   │   └── workflow_service.py # LangGraph orchestration + DB persistence + audit logs
│   ├── graph/                # LangGraph nodes and state
│   │   ├── llm.py            # OpenAI / Gemini LLM wrapper with retry/backoff
│   │   ├── state.py          # ContractReviewState TypedDict
│   │   ├── nodes/
│   │   │   ├── secure_intake.py
│   │   │   ├── clause_segmentation.py
│   │   │   ├── legal_retrieval.py
│   │   │   ├── deviation_analysis.py
│   │   │   ├── obligation_extraction.py
│   │   │   ├── validation.py
│   │   │   ├── counsel_review.py
│   │   │   ├── reporting.py
│   │   │   └── manual_review.py
│   │   └── graph.py          # LangGraph definition and compilation
│   ├── rag/
│   │   ├── loader.py         # PyMuPDF + pandas document loading
│   │   ├── chunker.py        # 500-800 char chunking with overlap
│   │   ├── embedder.py       # Sentence Transformers embedding
│   │   ├── vector_store.py   # ChromaDB / FAISS abstraction
│   │   ├── retriever.py      # Top-3 retrieval + citation builder
│   │   └── indexer.py        # Knowledge-pack indexing CLI
│   ├── models/               # SQLAlchemy ORM models
│   │   └── db_models.py
│   ├── db/
│   │   ├── database.py       # Engine & SessionLocal
│   │   └── init_db.py        # Database initialization script
│   ├── schemas/              # Pydantic request/response schemas
│   │   └── api_schemas.py
│   └── tests/
│       ├── test_rag.py
│       ├── test_graph.py
│       ├── test_api.py
│       ├── test_safety.py
│       └── test_validation.py
│
├── knowledge_pack/           # Approved playbook PDFs and JSON rules
│   └── playbooks/
│
├── data/                     # Synthetic contract test cases (3-5)
│   └── synthetic_cases/
│
├── .env.example
├── requirements.txt
├── README.md
├── architecture.md
└── plan_to_develop.md
```

---

## 9. System Flow Diagram

```mermaid
flowchart TD
    A["👤 User / Legal Counsel"] -->|Upload Contract + Matter| B["Frontend\nReact / HTML+JS"]
    B -->|REST API| C["FastAPI Backend\nPython 3.11+"]
    C -->|Trigger Workflow| D["LangGraph State Graph"]

    D --> N1["1. Secure Intake Node\nValidate file, parse PDF/CSV/JSON"]
    N1 --> N2["2. Clause Segmentation Node\nExtract clause types + source text"]
    N2 --> N3["3. Legal Retrieval Node\nTop-3 RAG chunks + citations"]
    N3 --> N4["4. Deviation Analysis Node\nClause vs Playbook benchmark"]
    N4 --> N5["5. Obligation Extraction Node\nParty, Owner, Date, Renewal, Notice"]
    N5 --> N6["6. Validation Node\nSchema + Safety + Policy checks"]

    N6 -->|FAIL| ERR["⚠️ Exception Path\nManual Review Queue"]
    N6 -->|PASS| N7["7. Counsel Review Node\n🔴 HUMAN INTERRUPT — Awaiting Approval"]

    N7 -->|REJECTED| REJ["❌ Rejection Path\nRationale logged to Audit"]
    N7 -->|APPROVED| N8["8. Reporting Node\nGenerate Final Evidence-Linked Report"]

    N8 --> RPT["📄 Final Report\nDeviations + Obligations + Citations"]

    C --> RAG["RAG Engine"]
    RAG --> L["PyMuPDF + pandas\nDocument Loader"]
    RAG --> CH["Chunker\n500–800 chars / 50–100 overlap"]
    RAG --> EM["Sentence Transformers\nEmbedder"]
    RAG --> VS["Vector Store\nChromaDB / FAISS"]

    C --> DB["Persistence Layer\nSQLite / PostgreSQL"]
    DB --- ENT["Users · Matters · Contracts\nClauses · Deviations · Obligations\nCounsel Decisions · Audit Logs"]
```

