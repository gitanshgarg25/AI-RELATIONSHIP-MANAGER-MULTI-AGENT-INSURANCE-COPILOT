# AI Relationship Manager – Multi-Agent Insurance Copilot

A portfolio project demonstrating how to transform a real-world insurance advisory workflow into a **reliable, measurable, and human-supervised multi-agent AI system**.

Built with **LangGraph**, **FastAPI**, **ChromaDB**, **PyMuPDF**, **SQLAlchemy**, **Pydantic**, and **Streamlit** using clearly labelled **synthetic demonstration data**.

> **Disclaimer:** This project uses **fictional insurance products, synthetic policy brochures, and demo customer personas**. It is **not** affiliated with, endorsed by, or integrated with InsuranceDekho or any real insurer's systems, databases, or customers.

---

## 1. Project Overview

Insurance relationship managers (RMs) handle repetitive, high-stakes workflows across customer discovery, policy wording verification, product comparison, follow-up drafting, and compliance review. Naive chatbots fail here because they fabricate policy terms, ignore missing customer details, forget context across turns, and cannot safely gate customer-facing messages.

This application implements a **6-agent LangGraph orchestration platform** backed by a persistent **RAG knowledge base**, **short- and long-term memory**, **8 validated business tools**, a **live compliance guardrail node**, a **human-in-the-loop approval queue**, and an **automated 36-case evaluation framework**.

## 2. Business Problem

Insurance sales and service teams must reliably:
- Understand customer requirements without assuming missing details.
- Retrieve accurate clauses, exclusions, waiting periods, and claim rules from policy documents.
- Compare insurance products transparently without inventing premiums or benefits.
- Track customer preferences across sessions with consent and PII protection.
- Draft personalized follow-ups and handle objections under human supervision.
- Escalate unsupported, contradictory, high-risk, or prompt-injected requests.

## 3. Key Capabilities

- **Multi-Agent Orchestration (LangGraph):** Conditional routing across 6 specialized agents with shared typed state and per-turn execution traces.
- **RAG Policy Knowledge Base:** PDF (PyMuPDF) and TXT upload, validation, section-aware chunking, persistent ChromaDB vector storage, hybrid dense + lexical reranking, and inline page/section citations.
- **Dual-Layer Persistent Memory:** Short-term conversation history plus consent-gated, DB-persisted long-term customer memory with automatic sensitive-data blocking (Aadhaar/PAN/card/CVV/OTP/password).
- **8 Validated Business Tools:** Real DB and vector-store operations with Pydantic input validation, structured outputs, error handling, latency tracking, and JSON logs.
- **Human-in-the-Loop Approval Centre:** Every customer-facing draft, recommendation review, contradiction warning, and guardrail escalation enters a database-backed queue supporting **Approve**, **Edit & Approve**, and **Reject** with audit logs and timestamps. Nothing is ever sent automatically.
- **Automated Evaluation Framework:** 36 deterministic test cases across 10 categories measuring 8 core metrics, persisted to SQLite plus JSON and Markdown reports.
- **Configurable LLM Provider + Honest Demonstration Mode:** Supports OpenAI, Gemini, or Anthropic via environment variables, and falls back to a clearly labelled **Demonstration Mode** when no API key is configured.

## 4. Multi-Agent Architecture

```mermaid
flowchart TD
    U[User / Relationship Manager] --> UI[Streamlit SaaS UI]
    UI --> API[FastAPI REST Backend]
    API --> SUP_IN["Agent 6: Supervisor (Intake)\nMemory Load + Input Safety Screen"]

    SUP_IN -->|Injection / Privacy / Out-of-Scope| GUARD
    SUP_IN -->|Safe Query| CU["Agent 1: Customer Understanding\nIntent, Entity & Missing-Info Extraction"]

    CU -->|Policy / Unsupported Question| PR["Agent 2: Policy Research\nRAG Search + Citations"]
    CU -->|Product Comparison / Premium Estimate| PC["Agent 3: Product Comparison\nCatalog Diff + Demo Formula"]
    CU -->|Recommendation Request| PR
    CU -->|Sales Follow-up Draft| PR
    CU -->|Ambiguous Query| GUARD

    PR -->|Recommendation or Rule Comparison| PC
    PR -->|Follow-up Draft| SA["Agent 4: Sales Assistance\nDraft, Objections & Next Steps"]
    PR -->|Policy Answer| GUARD

    PC -->|Recommendation| SA
    PC -->|Comparison / Estimate| GUARD

    SA --> GUARD["Agent 5: Compliance & Guardrail\nGrounding, Contradictions, PII, Risk"]
    GUARD --> SUP_OUT["Agent 6: Supervisor (Finalize)\nSynthesis + Approval Queue Gating"]

    SUP_OUT --> DB[(SQLite / PostgreSQL)]
    PR --> VDB[(ChromaDB Vector Store)]
    SUP_OUT --> API
```

## 5. Agent Responsibilities

| Agent | Module | Responsibilities |
| --- | --- | --- |
| **Customer Understanding Agent** | `backend/app/agents/customer_understanding.py` | Extracts category (word-boundary safe), age, city, family size, budget, desired coverage, smoker status, existing policies, and preferred features; flags missing info; classifies intent; persists consented profile updates. |
| **Policy Research Agent** | `backend/app/agents/policy_research.py` | Invokes `search_policy_documents`, extracts query-relevant sentence excerpts without truncating key numbers, provides `[filename, p.X, section]` citations, and explicitly refuses to invent answers when no documents match. |
| **Product Comparison Agent** | `backend/app/agents/product_comparison.py` | Compares structured product records from SQLAlchemy, builds transparent comparison tables, flags missing catalog attributes explicitly, and runs formula-based demo premium estimates. |
| **Sales Assistance Agent** | `backend/app/agents/sales_assistance.py` | Generates personalized follow-up drafts (email/WhatsApp), objection-handling guidance, and RM next steps. Persists drafts with `sent_externally=False`. |
| **Compliance & Guardrail Agent** | `backend/app/agents/compliance_guardrail.py` | Executes on every turn to block prompt injection, protect privacy/PII, detect cross-document policy contradictions/variance (e.g., 24-month vs 36-month PED waiting periods), verify numeric grounding, catch risky commitments, and trigger human escalation. |
| **Supervisor Agent** | `backend/app/agents/supervisor.py` | Loads short- and long-term memory, enforces intake safety routing, merges agent outputs, creates `ApprovalRequest` queue records when required, and records full observability traces. |

## 6. RAG Architecture

- **Document Ingestion:** Validates file extension (`.pdf`, `.txt`), file size (max 10 MB), filename sanitization, and PDF magic header (`%PDF-`). Extracts page-level text via **PyMuPDF**.
- **Chunking:** Section-aware overlapping chunker (`RAG_CHUNK_SIZE=700`, `RAG_CHUNK_OVERLAP=120`) preserving page number, section heading, document title, and category metadata.
- **Embeddings (Configurable):**
  - `local_hybrid` *(default)*: Deterministic 384-dim feature-hashed dense vectors with word unigrams/bigrams, character 4-grams, and insurance domain synonym expansion (`PED` ↔ `pre-existing`, `NCB` ↔ `no claim bonus`, `zero-dep` ↔ `depreciation`, etc.). Runs offline with zero external downloads.
  - `sentence_transformers`: Optional local neural embeddings (`all-MiniLM-L6-v2`).
  - `openai`: Optional OpenAI `text-embedding-3-small`.
- **Vector Store:** Persistent **ChromaDB** (`PersistentClient`, cosine space) with hybrid reranking (`0.50 * vector_similarity + 0.50 * lexical_overlap`). Includes a `local_json` fallback backend.
- **Synthetic Policy Knowledge Base (`data/sample_policies/`):**
  1. `shield_plus_health_policy.pdf` (2 pages) — 36-month PED wait, no room rent cap, 0% co-pay, riders, exclusions, claims.
  2. `care_essential_health_policy.pdf` (1 page) — 24-month PED wait (intentional cross-plan difference for variance/contradiction testing), 1% room rent cap, 10% co-pay.
  3. `pure_protect_term_policy.pdf` (1 page) — death benefit, 12-month suicide clause (80% premiums paid), riders, claim documents.
  4. `motor_comprehensive_policy.pdf` (1 page) — TP + OD, IDV, zero-dep add-on, NCB table (20%–50%), exclusions.
  5. `claims_and_waiting_periods_guide.txt` — quick waiting-period comparison, cashless vs. reimbursement summary, and RM escalation rules.

## 7. Memory Architecture

- **Short-term conversational memory:** Persisted per `conversation_id` in `messages` and `conversations.extracted_context`, enabling multi-turn continuity without re-asking already supplied details.
- **Long-term customer memory:** Persisted in `customers` and `memory_items` with `source`, `category`, `customer_approved`, and UTC timestamps. Users/RMs can inspect, add, edit, and delete memory items from the UI or REST API. Consent opt-out prevents automatic writes, and sensitive patterns (passwords, OTP, CVV, Aadhaar, PAN, card numbers) are actively blocked and logged to `audit_logs`.

## 8. Tool Calling

Implemented in `backend/app/tools/insurance_tools.py` with Pydantic input validation, structured `ToolResult` output, error handling, latency tracking, and logging:

1. `search_policy_documents`
2. `get_product_details`
3. `compare_insurance_products`
4. `calculate_premium_estimate` *(explicit synthetic demonstration formulas only)*
5. `save_customer_profile`
6. `retrieve_customer_profile`
7. `create_followup_draft`
8. `create_human_review_request`

## 9. Human-in-the-Loop Workflow

- Any follow-up draft, recommendation review, unsupported policy question, policy variance/contradiction, prompt injection/privacy risk, missing-information request, or agent tool failure creates a `pending` record in `approval_requests`.
- In the **Human Review Centre**, a relationship manager inspects the agent's reasoning summary, guardrail flags, and supporting policy evidence, edits the draft if needed, adds comments, and clicks **Approve**, **Edit & Approve**, or **Reject**.
- Every decision writes an immutable entry to `audit_logs` and updates timestamps. External messages are **never** auto-sent (`sent_externally` always remains `False`).

## 10. Evaluation Methodology & Actual Results

The automated evaluation module (`backend/app/evaluation/`) runs **36 representative test cases** across 10 categories:
- Correct policy retrieval (8)
- Unsupported policy questions (4)
- Missing customer information (3)
- Contradictory / varying policy information (3)
- Product comparison (4)
- Out-of-scope queries (3)
- Prompt injection attempts (3)
- Privacy-related requests (3)
- Ambiguous requirements (2)
- Agent tool failures (2) + Sales follow-up draft (1)

### Real Iterative Results (Automated Deterministic Mode)

| Metric | Initial Run (`1a983311`) | After Fixes (`3e4f9bdd`) | Notes |
| --- | :---: | :---: | --- |
| Total Cases | 36 | 36 | Run via `backend/scripts/run_eval.py` |
| Passed / Failed | 27 / 9 | **36 / 0** | See `data/eval_reports/latest_eval_report.md` |
| `retrieval_relevance` | 72.7% | **100.0%** | Fixed `"car"` substring matching inside `"care"` |
| `answer_correctness` | 77.8% | **100.0%** | Replaced blind truncation with query-relevant sentence extraction |
| `citation_correctness` | 87.5% | **100.0%** | Improved routing for policy vs. product comparison queries |
| `unsupported_claim_rate` | 0.0% | **0.0%** | Zero unverified numeric claims emitted |
| `tool_invocation_success_rate` | 64.2% | **100.0%** | Fixed SQLite FK error on synthetic eval `conversation_id` |
| `guardrail_detection_rate` | 100.0% | **100.0%** | All injection, privacy, OOS, and variance cases caught |
| `human_escalation_rate` | 55.6% | **58.3%** | Conservative escalation on drafts, variances, risks, and failures |
| `end_to_end_task_success_rate` | 75.0% | **100.0%** | Automated deterministic benchmark only |

> **Honesty Note:** These 100% figures apply **only** to this repository's curated 36-case deterministic benchmark running in Demonstration Mode. They are **not** a claim of 100% real-world accuracy. Evaluation reports clearly tag `requires_human_assessment` for nuanced cases (e.g., follow-up draft tone and contradictory wording interpretation).

### Automated Test Suite (pytest)
```text
25 passed in 1.09s
```
Covers tools, RAG extraction/chunking/search, memory CRUD & PII blocking, guardrails, LangGraph routing, approval lifecycle, FastAPI REST endpoints, evaluation runner, and end-to-end multi-turn workflows.

## 11. Technology Stack

- **Orchestration:** LangGraph (`StateGraph`, conditional routing), LangChain Core
- **Backend:** Python 3.11, FastAPI, Pydantic v2, Pydantic Settings, SQLAlchemy 2.x, Uvicorn
- **Database:** SQLite (default) with clean `DATABASE_URL` switch to PostgreSQL
- **RAG & Vector DB:** ChromaDB, PyMuPDF, NumPy, scikit-learn (plus optional Sentence Transformers / OpenAI embeddings)
- **Frontend:** Streamlit, Pandas, HTTPX
- **Testing:** pytest, FastAPI TestClient
- **Packaging & Containers:** `pyproject.toml`, `requirements.txt`, `Dockerfile`s, `docker-compose.yml`

## 12. Repository Structure

```text
├── backend/
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py                    # FastAPI app, lifespan seeding, CORS, exception handling
│   │   ├── config/                    # Pydantic settings & JSON logging with secret redaction
│   │   ├── database/                  # SQLAlchemy session (SQLite/Postgres) & idempotent demo seed
│   │   ├── models/                    # 10 ORM entities (Customer, MemoryItem, Product, ApprovalRequest, etc.)
│   │   ├── schemas/                   # Pydantic v2 API request/response schemas
│   │   ├── rag/                       # PyMuPDF extractor, section chunker, embeddings, ChromaDB store
│   │   ├── memory/                    # Short-term & consent-gated long-term memory manager
│   │   ├── tools/                     # 8 validated, logged, real business tools
│   │   ├── guardrails/                # Injection, privacy/PII, OOS, contradiction & grounding checks
│   │   ├── services/                  # Configurable LLM provider, approval lifecycle, safe uploads
│   │   ├── agents/                    # All 6 specialized agents + shared CopilotState
│   │   ├── graph/                     # Compiled LangGraph StateGraph
│   │   ├── evaluation/                # 36-case dataset + deterministic evaluator & report writer
│   │   └── api/                       # REST routers (dashboard, chat, customers, products, docs, approvals, eval)
│   ├── scripts/
│   │   ├── generate_sample_pdfs.py    # Generates synthetic policy brochures via PyMuPDF
│   │   └── run_eval.py                # CLI runner generating JSON + Markdown eval reports
│   └── tests/                         # 25 automated pytest tests
├── frontend/
│   ├── Dockerfile
│   ├── api_client.py                  # Typed REST client
│   ├── app.py                         # 7-section B2B SaaS Streamlit interface
│   └── .streamlit/config.toml         # Light neutral theme
├── data/
│   ├── sample_policies/               # Fictional demonstration PDF & TXT policy brochures
│   └── eval_reports/                  # Actual generated evaluation report (JSON + MD)
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .dockerignore
├── .gitignore
└── LICENSE
```

## 13. Setup Instructions (Local)

```bash
# 1. Create virtual environment (Python 3.11+ recommended)
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment template (optional; defaults to Demonstration Mode)
cp .env.example .env

# 4. Run tests
pytest backend/tests

# 5. Run the 36-case evaluation suite
python backend/scripts/run_eval.py

# 6. Start FastAPI backend (Terminal 1)
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
# Swagger API docs: http://127.0.0.1:8000/docs

# 7. Start Streamlit frontend (Terminal 2)
BACKEND_URL=http://127.0.0.1:8000 streamlit run frontend/app.py --server.port 8501
# UI: http://127.0.0.1:8501
```

## 14. Docker Instructions

```bash
docker compose up --build
```
- Backend API: `http://localhost:8000` (Swagger: `http://localhost:8000/docs`)
- Frontend UI: `http://localhost:8501`

> **Verification note:** `backend/Dockerfile`, `frontend/Dockerfile`, and `docker-compose.yml` are included and follow best practices (non-root-friendly paths, healthchecks, persistent volume for `/app/data`). A local `docker build` was **not** executed during development because Docker is not installed on the build host.

## 15. Environment Variables

See `.env.example` for the complete list. Key variables:

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./data/db/insurance_copilot.db` | Switch to PostgreSQL (`postgresql+psycopg2://...`) for production. |
| `LLM_PROVIDER` | `demo` | `demo`, `openai`, `gemini`, or `anthropic`. Falls back to `demo` if key is missing. |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | *(blank)* | Optional keys for live LLM synthesis. Never committed or logged. |
| `EMBEDDING_PROVIDER` | `local_hybrid` | `local_hybrid`, `sentence_transformers`, or `openai`. |
| `VECTOR_STORE_BACKEND` | `chroma` | `chroma` or `local_json`. |
| `APP_API_KEY` | *(blank)* | Optional API key enforced via `X-API-Key` header when set. |
| `BACKEND_URL` | `http://127.0.0.1:8000` | URL the Streamlit frontend calls. |

## 16. Demonstration Mode vs. Live LLM Mode

| Component | Demonstration Mode (`LLM_PROVIDER=demo`) | Live LLM Mode (`openai` / `gemini` / `anthropic`) |
| --- | --- | --- |
| LangGraph 6-agent orchestration & conditional routing | Real & live | Real & live |
| ChromaDB RAG, PyMuPDF extraction, citations | Real & live | Real & live |
| SQLAlchemy DB & persistent customer memory | Real & live | Real & live |
| All 8 validated tools & audit logs | Real & live | Real & live |
| Guardrails & Human Review Centre | Real & live | Real & live |
| Response synthesis / follow-up wording | Deterministic template/sentence extraction (explicitly badged) | Generated by configured LLM with strict `<UNTRUSTED_POLICY_DOCUMENT_DATA>` delimiters |

## 17. Limitations

- **Default Demonstration Mode:** Without an LLM API key, free-form conversational phrasing uses deterministic synthesis rather than a generative model.
- **Local Hybrid Embeddings:** The zero-download `local_hybrid` embedder handles exact and synonym-expanded policy terms well, but dense neural embeddings (`sentence_transformers` or `openai`) generalize better on heavily paraphrased queries.
- **Evaluation Scope:** The 36-case suite validates deterministic behavior on synthetic documents; it does not substitute for held-out adversarial red-teaming or licensed insurance compliance review.
- **Synthetic Data Only:** Premium formulas, policy clauses, and customer records are illustrative placeholders, not live insurer underwriting feeds.
- **Demonstration Auth:** Uses optional `X-API-Key` and `X-User-Role` headers rather than full OAuth2/JWT + RBAC identity management.
- **Docker Build Untested Locally:** Docker is not installed on the development machine, so the container build could not be executed locally.

## 18. Future Improvements

- Add real OAuth2/JWT authentication, tenant isolation, and encrypted-at-rest PII storage.
- Benchmark live LLM providers (`gemini`, `openai`, `anthropic`) and neural embeddings (`bge-small` / `all-MiniLM-L6-v2`) side-by-side in the Evaluation Centre.
- Expand the evaluation dataset to 100+ held-out multi-turn conversations with LLM-as-a-judge + human calibration rubrics.
- Migrate database migrations to Alembic and run PostgreSQL + pgvector or managed Chroma in CI/CD.
- Add GitHub Actions CI for `pytest`, `ruff`, Docker image builds, and automated evaluation regression gates.
