# AI Insurance Assistant — Relationship Manager Copilot

A clean, practical, intermediate-level AI web application that helps an insurance relationship manager answer policy questions from PDF brochures, compare insurance products, track customer records, and review follow-up drafts before sending.

Built with **Python, FastAPI, ChromaDB, PyMuPDF, SQLAlchemy (SQLite), Pydantic, and Streamlit**.

> **Disclaimer:** All insurance products, policy documents, and customer records in this repository are **fictional demonstration data**. This project is **not** affiliated with or connected to InsuranceDekho or any real insurer system.

---

## 1. Project Overview

Insurance relationship managers regularly switch between policy PDFs, product spreadsheets, customer notes, and follow-up emails. This application brings those workflows into one simple interface powered by **one main AI assistant** calling **5 real Python tools** backed by **RAG document search** and **SQLite storage**.

For a beginner-friendly walkthrough of the actual code, read [PROJECT_LEARNING_GUIDE.md](PROJECT_LEARNING_GUIDE.md).

## 2. Business Problem

- Answering policy wording questions (waiting periods, exclusions, room rent limits, claims) accurately without inventing clauses.
- Comparing plans transparently even when some product attributes are missing.
- Keeping track of customer details and preferences across chats without saving sensitive IDs or passwords.
- Drafting follow-up messages quickly while ensuring a human reviews and approves every message before sending.

## 3. Main Features

- **Single AI Insurance Assistant:** One clearly defined `SYSTEM_PROMPT`, simple intent handling, and direct Python tool calling (`backend/app/services/assistant_service.py`).
- **Policy Document Q&A (RAG):** Upload `.pdf` or `.txt` files, extract text via PyMuPDF, split into overlapping chunks, store embeddings in ChromaDB, and answer questions with filename/page/section citations.
- **Product Comparison:** Select 2–5 fictional products stored in SQLite, inspect a structured comparison table (with missing attributes clearly labelled `"Not specified"`), and ask the AI to explain the differences.
- **Customer Records & Session Memory:** Save, view, edit, and delete customer records and notes in SQLite while preserving session conversation history. Blocks sensitive keys/patterns (passwords, OTPs, CVVs, Aadhaar/PAN/card numbers).
- **Follow-up Draft Approval:** Generate email/WhatsApp drafts that stay pending in SQLite until a human clicks **Approve**, **Save Edit & Approve**, or **Reject**. Nothing is ever auto-sent.
- **Basic Safeguards:** Input validation, sensitive-data masking, document support checks, API error handling, and explicit refusal when policy documents lack supporting information.
- **Configurable LLM Provider + Honest Demo Mode:** Supports OpenAI, Gemini, or Anthropic via `.env`. When no API key is configured, it runs in clearly labelled **Demonstration Mode** using the real RAG store and SQLite database.

## 4. Technology Stack

- **Backend API:** Python 3.11, FastAPI, Uvicorn, Pydantic v2
- **Database:** SQLite via SQLAlchemy 2.x (PostgreSQL-ready via `DATABASE_URL`)
- **RAG & Vector Search:** PyMuPDF, ChromaDB, NumPy (`local_hybrid` default embeddings; optional `sentence_transformers` or `openai`)
- **Frontend:** Streamlit, Pandas, HTTPX
- **Testing & Evaluation:** pytest + 18-case evaluation script

## 5. Architecture Diagram

```mermaid
flowchart LR
    U[Relationship Manager] --> UI[Streamlit UI — 6 Pages]
    UI -->|HTTP / JSON| API[FastAPI Backend]
    API --> AS["Single AI Insurance Assistant\n(assistant_service.py)"]
    AS --> VAL["Basic Validation & Support Checks\n(guardrails/checks.py)"]
    AS --> TOOLS["5 Python Tools\n(tools/insurance_tools.py)"]
    TOOLS --> VDB[(ChromaDB Vector Store)]
    TOOLS --> DB[(SQLite Database)]
    AS -.->|Optional API Key| LLM[OpenAI / Gemini / Anthropic]
```

## 6. RAG Workflow

1. User uploads a `.pdf` or `.txt` file (max 10 MB) on the **Policy Document Library** page.
2. `validate_file_safety()` checks extension, size, and `%PDF-` signature (`backend/app/rag/extractor.py`).
3. PyMuPDF extracts text per page; `chunk_pages()` splits it into overlapping chunks with page and section metadata (`backend/app/rag/chunker.py`).
4. Embeddings are generated via `local_hybrid` (offline deterministic 384-dim vectors with insurance synonym expansion) or an optional external provider (`backend/app/rag/embeddings.py`).
5. Chunks and vectors are stored in ChromaDB (`data/chroma/`).
6. When asked a question, `search_policy_documents()` runs hybrid vector + lexical search and returns top matching chunks with citations. If no chunk matches, the assistant states it could not find supporting information.

## 7. Tool Calling

Five real Python functions in `backend/app/tools/insurance_tools.py`:

1. `search_policy_documents()` — semantic search over uploaded policy docs in ChromaDB.
2. `compare_products()` — side-by-side comparison of 2–5 stored SQLite product records.
3. `get_product_details()` — fetch one product record from SQLite.
4. `save_customer_details()` — validate and save/update customer fields in SQLite.
5. `create_followup_draft()` — save a follow-up draft and add a pending human review entry (never auto-sends).

## 8. Database & Memory

- **SQLite file:** `data/db/insurance_copilot.db` (auto-created and seeded with 7 fictional products, 4 demo customers, and 5 synthetic policy documents on first run).
- **Session history:** Stored in `conversations` and `messages` tables so the assistant tracks context within a chat.
- **Saved customer records:** Stored in `customers` and `memory_items` tables with full create/edit/delete support in the UI and REST API. Sensitive IDs, cards, OTPs, and passwords are blocked.

## 9. Human Approval Workflow

Every follow-up draft is saved with `status = "draft_pending_approval"` and `sent_externally = False`. On the **Follow-up Drafts** page, a relationship manager can edit the text, add comments, and choose **Approve**, **Save Edit & Approve**, or **Reject**. Status updates and reviewer timestamps are persisted in SQLite.

## 10. Testing & Evaluation Results

All tests and evaluation checks were executed locally in **Demonstration Mode**:

- **pytest suite (`backend/tests/`):** **25 passed, 0 failed** in `0.99s` (includes real PyMuPDF PDF extraction & duplicate-cleanup test, LLM HTTP/malformed-JSON fallback test, `/health` version check, tools, memory, safeguards, approvals, API, and end-to-end workflow).
- **18-case evaluation suite (`python backend/scripts/run_eval.py`):** **18 passed, 0 failed (100.0% pass rate)** across document retrieval (5), no supporting info (3), product comparison (3), invalid inputs (2), missing customer details (2), tool failures (2), and unsupported claim/draft safety (1).
- Report saved to [`data/eval_reports/latest_eval_report.md`](data/eval_reports/latest_eval_report.md).

> **Note:** The 18/18 result reflects this repository's curated deterministic test cases in Demonstration Mode. It is **not** a claim of 100% real-world accuracy with arbitrary queries or live LLMs.

## 11. Project Structure

```text
├── backend/
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py                  # FastAPI app & startup seeding
│   │   ├── config/                  # Settings (.env) & JSON logging
│   │   ├── database/                # SQLAlchemy session & fictional demo seed
│   │   ├── models/                  # SQLite ORM tables
│   │   ├── schemas/                 # Pydantic request/response schemas
│   │   ├── rag/                     # Extractor, chunker, embeddings, ChromaDB store
│   │   ├── memory/                  # Session history & customer note helpers
│   │   ├── tools/                   # 5 validated Python tools
│   │   ├── guardrails/              # Basic input validation & document support checks
│   │   ├── services/                # assistant_service.py, llm_provider.py, document_service.py, approval_service.py
│   │   ├── evaluation/              # 18-case dataset & simple pass/fail runner
│   │   └── api/                     # FastAPI REST routers
│   ├── scripts/                     # generate_sample_pdfs.py & run_eval.py
│   └── tests/                       # 25 pytest tests
├── frontend/
│   ├── Dockerfile
│   ├── api_client.py                # HTTP client calling FastAPI
│   ├── app.py                       # 6-page Streamlit interface
│   └── .streamlit/config.toml       # Light theme config
├── data/
│   ├── sample_policies/             # 4 synthetic PDF brochures + 1 TXT guide
│   └── eval_reports/                # Generated evaluation report (JSON + MD)
├── PROJECT_LEARNING_GUIDE.md        # Code walkthrough for beginners/interviews
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt
└── .env.example
```

## 12. Installation & Running Locally

```bash
# 1. Create and activate virtual environment (Python 3.11+)
python3.11 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Optional: copy .env.example to .env and add an LLM API key
cp .env.example .env

# 4. Run tests and evaluation
pytest backend/tests
python backend/scripts/run_eval.py

# 5. Start FastAPI backend (Terminal 1)
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
# Swagger docs: http://127.0.0.1:8000/docs

# 6. Start Streamlit frontend (Terminal 2)
BACKEND_URL=http://127.0.0.1:8000 streamlit run frontend/app.py --server.port 8501
# App UI: http://127.0.0.1:8501
```

## 13. Environment Variables

See `.env.example` for all options. Most important variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./data/db/insurance_copilot.db` | Database connection URL (SQLite or PostgreSQL). |
| `LLM_PROVIDER` | `demo` | `demo`, `openai`, `gemini`, or `anthropic`. |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | *(blank)* | Optional API key for live LLM answers. |
| `EMBEDDING_PROVIDER` | `local_hybrid` | `local_hybrid` (offline), `sentence_transformers`, or `openai`. |
| `VECTOR_STORE_BACKEND` | `chroma` | `chroma` or `local_json`. |
| `BACKEND_URL` | `http://127.0.0.1:8000` | Backend URL used by the Streamlit app. |

## 14. Screenshots

All screenshots below were captured directly from the locally running Streamlit app in Demonstration Mode (fictional data).

### Dashboard
![Dashboard showing KPIs, pending drafts, and latest evaluation score](docs/screenshots/01_dashboard.png)

### AI Insurance Assistant (RAG Policy Q&A with Citations)
![AI Insurance Assistant answering a policy waiting-period question with source citations](docs/screenshots/02_ai_assistant.png)

### Policy Document Library
![Policy Document Library upload, search, and indexed documents table](docs/screenshots/03_policy_library.png)

### Product Comparison
![Side-by-side comparison of fictional health insurance plans](docs/screenshots/04_product_comparison.png)

### Customer Records
![SQLite customer record editing and notes interface](docs/screenshots/05_customer_records.png)

### Follow-up Drafts & Approval
![Human-in-the-loop follow-up draft editing and approval controls](docs/screenshots/06_followup_drafts.png)

## 15. Limitations & Future Improvements

**Limitations:**
- Defaults to Demonstration Mode when no LLM API key is configured.
- Offline `local_hybrid` embeddings work well for domain keywords, while neural embeddings handle broader paraphrasing better.
- Fictional products, policies, and customer records only.
- Uses optional header-based demo API key/role checks instead of full user login/OAuth.
- `docker-compose.yml` and Dockerfiles are provided, though Docker is not installed on the local machine used during development.

**Future Improvements:**
- Add proper user authentication (login/JWT) and database migrations (Alembic).
- Test with a live LLM API key and neural embeddings (`all-MiniLM-L6-v2`) on a larger held-out question set.
- Verify Docker builds in CI/CD (GitHub Actions) alongside automated `pytest` checks.
