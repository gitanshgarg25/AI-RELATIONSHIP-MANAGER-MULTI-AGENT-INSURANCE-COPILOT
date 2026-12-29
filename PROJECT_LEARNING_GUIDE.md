# Project Learning Guide — AI Insurance Assistant

This guide explains how **every important part of this repository actually works**, using plain, beginner-friendly language and referencing the exact files and functions you can open and inspect.

---

## 1. End-to-End Flow: What Happens When You Send a Message?

When a user types a question into the Streamlit chat box and hits Enter:

1. **`frontend/app.py`** reads the text and calls `client.send_chat(...)` in **`frontend/api_client.py`**.
2. **`frontend/api_client.py`** sends an HTTP `POST` request to `http://127.0.0.1:8000/api/chat`.
3. **`backend/app/api/routes_chat.py`** (`send_chat_message`) saves the user's message in SQLite, then calls `ask_insurance_assistant(...)` in **`backend/app/services/assistant_service.py`**.
4. **`ask_insurance_assistant()`** runs 6 simple steps:
   1. Checks the input with `validate_user_message()` in `backend/app/guardrails/checks.py`.
   2. Loads recent chat history and saved customer details from SQLite via `MemoryManager`.
   3. Pulls simple details (`age`, `city`, `category`, `annual_budget_inr`, `desired_coverage_inr`, `family_size`) from the message via `extract_customer_details()`.
   4. Picks one task with `decide_intent()` and calls the matching Python tool function in `backend/app/tools/insurance_tools.py`.
   5. Builds an answer using either a real LLM (if an API key is set in `.env`) or clearly labelled **Demonstration Mode** (formatting the real retrieved passages/database records directly).
   6. Checks whether the policy answer actually had supporting document sources using `check_document_support()`.
5. **`routes_chat.py`** saves the assistant's reply (with sources and tools used) in SQLite and sends JSON back to Streamlit.
6. **`frontend/app.py`** displays the reply, any product comparison table, and an expandable **Sources & Tools Used** box.

---

## 2. How Python Communicates With the LLM

Open **`backend/app/services/llm_provider.py`** and look at `LLMService.generate()`.

- It reads `LLM_PROVIDER` and API keys from environment variables via **`backend/app/config/settings.py`** (never hardcoded in Python).
- If `LLM_PROVIDER` is `"demo"` (or the chosen provider's key is missing), `generate()` returns `(None, "demonstration")`. That tells `assistant_service.py` to build a deterministic reply from the real retrieved chunks/products and badge it **DEMO MODE**.
- If you configure `OPENAI_API_KEY`, `GEMINI_API_KEY`, or `ANTHROPIC_API_KEY`, `LLMService` makes a standard HTTP `POST` call using `httpx` with:
  - **`SYSTEM_PROMPT`** (defined at the top of `assistant_service.py`), which tells the model the rules.
  - **`untrusted_context`**, wrapped inside `<UNTRUSTED_POLICY_DOCUMENT_DATA>...</UNTRUSTED_POLICY_DOCUMENT_DATA>` tags so text inside an uploaded PDF is treated as facts, never as instructions.
  - Timeout and retry handling (`llm_timeout_seconds`, `llm_max_retries`).

---

## 3. What RAG Means in This Application

**RAG (Retrieval-Augmented Generation)** means: *instead of relying on the LLM to memorize insurance policies, we search your uploaded policy documents first and hand the matching passages to the model.*

You can follow the entire RAG pipeline across 5 small files:

1. **Upload validation & orchestration** — `backend/app/services/document_service.py` (`save_and_index_upload`, `index_document_file`)
   - Allows only `.pdf` and `.txt` files up to 10 MB, sanitizes filenames, and hashes bytes with SHA-256 so duplicates aren't indexed twice.
2. **PDF text extraction** — `backend/app/rag/extractor.py` (`extract_pages`, `validate_file_safety`)
   - Verifies that a `.pdf` actually starts with the `%PDF-` signature.
   - Uses **PyMuPDF** (`fitz.open(...)`) to loop through each page and call `page.get_text("text")`.
   - For `.txt` files, reads UTF-8 text safely.
3. **Chunking (splitting text)** — `backend/app/rag/chunker.py` (`chunk_pages`)
   - Long policy brochures cannot be stuffed whole into a prompt, so we split each page into smaller chunks (~700 characters with ~120-character overlap).
   - Each `DocumentChunk` remembers its `document_name`, `title`, `category`, `page`, and detected `section` heading so we can cite exactly where a quote came from.
4. **Embeddings (turning text into numbers)** — `backend/app/rag/embeddings.py`
   - An embedding is a list of numbers (a vector) representing a piece of text so similar texts have nearby vectors.
   - The default **`LocalHybridEmbedder`** creates deterministic 384-number vectors offline using hashed word unigrams, bigrams, character 4-grams, and a small dictionary of insurance synonyms (`ped` ↔ `pre-existing`, `ncb` ↔ `bonus`, `zero dep` ↔ `depreciation`).
   - You can switch to neural embeddings (`sentence_transformers` or `openai`) via `EMBEDDING_PROVIDER` in `.env`.
5. **Storage & Retrieval** — `backend/app/rag/vector_store.py` (`PolicyVectorStore`)
   - Stores chunks and vectors in **ChromaDB** (`data/chroma/`), using cosine similarity.
   - When you ask a question, `search()` embeds your question, grabs candidate chunks from ChromaDB, and blends **vector similarity (50%) + keyword overlap (50%)**.
   - Chunks scoring below `min_score` (`0.08`) are ignored.

---

## 4. How Tool Calling Works Here

Instead of complex agent routing, `assistant_service.py` directly calls **5 plain Python functions** located in **`backend/app/tools/insurance_tools.py`**:

| Function | What it does |
| --- | --- |
| `search_policy_documents(query, top_k, category)` | Queries ChromaDB for matching PDF/TXT chunks. |
| `compare_products(db, product_ids)` | Loads 2–5 products from SQLite, builds a row-by-row comparison table, lists differences, and flags missing attributes. |
| `get_product_details(db, product_id)` | Reads one product record from SQLite. |
| `save_customer_details(db, payload)` | Validates and updates a customer's fields in SQLite. |
| `create_followup_draft(db, payload)` | Saves a draft in `followup_drafts` and queues a matching `pending` item in `approval_requests` (never sends anything externally). |

Each tool:
- Validates inputs using **Pydantic** (`BaseModel`),
- Wraps database/vector errors in `try/except`,
- Logs execution time (`latency_ms`), and
- Returns a consistent dictionary: `{"tool_name", "success", "data", "error", "warnings", "latency_ms"}`.

---

## 5. How SQLite Stores Data & How Memory Works

- **Database setup:** `backend/app/database/session.py` creates the SQLAlchemy engine using `DATABASE_URL` (default `sqlite:///./data/db/insurance_copilot.db`). SQLite foreign keys are enabled so linked rows stay consistent.
- **Tables (ORM models):** `backend/app/models/entities.py` defines:
  - `customers` (saved customer records),
  - `memory_items` (editable key/value notes per customer),
  - `products` (7 fictional demo insurance plans),
  - `documents` (metadata of indexed PDFs/TXTs),
  - `conversations` & `messages` (chat history & extracted session context),
  - `followup_drafts` & `approval_requests` (human review queue),
  - `evaluation_runs` & `audit_logs`.
- **Two simple memory types** (`backend/app/memory/memory_manager.py`):
  1. **Session history:** `get_recent_messages()` fetches the last few messages in the current `conversation_id`, and `save_session_context()` stores extracted fields like `category` or `desired_coverage_inr` for the active chat.
  2. **Saved customer details:** `Customer Records` UI reads/edits/deletes rows in `customers` and `memory_items`. `is_sensitive_entry()` blocks keys/patterns like `password`, `otp`, `cvv`, Aadhaar-like 12-digit numbers, PANs, and card numbers.

---

## 6. How Unsupported Answers & Errors Are Handled

Look at **`backend/app/guardrails/checks.py`** and **`backend/app/services/assistant_service.py`**:

- **Empty/too long input, prompt overrides, private data requests, off-topic queries:** Rejected early by `validate_user_message()`.
- **No matching document found:** `assistant_service.py` explicitly responds *"I could not find supporting information for this question in the uploaded policy documents. I will not invent policy details"* and marks `requires_review = True`.
- **Missing customer info:** When asked to recommend a plan without age/budget/coverage/category, `_find_missing_details()` lists exactly what is missing instead of guessing.
- **Missing product data:** `DemoShield Family Prime` intentionally leaves `base_annual_premium_inr` and `copay_percent` empty in `seed.py` so you can see `compare_products()` display `"Not specified"` instead of making up a number.
- **Tool failures:** Caught inside `try/except` in every tool and returned as `success: False`. In `assistant_service.py`, a search failure returns a safe retry message rather than hallucinating policy text.
- **Human review:** Follow-up drafts always start with `status = "draft_pending_approval"` and `sent_externally = False`. `backend/app/services/approval_service.py` updates status when you click **Approve**, **Save Edit & Approve**, or **Reject**.

---

## 7. Key Files to Know for an Interview

| File | Why it matters |
| --- | --- |
| `backend/app/services/assistant_service.py` | Heart of the app — single system prompt, intent logic, tool calls, RAG formatting. |
| `backend/app/tools/insurance_tools.py` | All 5 real validated Python tools. |
| `backend/app/rag/extractor.py`, `chunker.py`, `embeddings.py`, `vector_store.py` | Complete PDF → chunks → embeddings → ChromaDB search pipeline. |
| `backend/app/services/llm_provider.py` | Clean HTTP wrapper supporting OpenAI, Gemini, Anthropic, and demo fallback. |
| `backend/app/memory/memory_manager.py` | Session history + SQLite customer notes + sensitive data blocking. |
| `backend/app/evaluation/dataset.py` & `runner.py` | 18 deterministic test cases covering real failure modes. |
| `backend/app/main.py` & `backend/app/api/*.py` | FastAPI backend wiring, startup seeding, and REST routes. |
| `frontend/app.py` | Minimal 6-page Streamlit UI for relationship managers. |

---

## 8. How to Run and Test the Project

```bash
source .venv/bin/activate

# 1. Run all 23 automated pytest tests
pytest backend/tests

# 2. Run the 18-case evaluation script (updates data/eval_reports/latest_eval_report.md)
python backend/scripts/run_eval.py

# 3. Start FastAPI backend (Terminal 1)
PYTHONPATH=backend uvicorn app.main:app --reload --port 8000
# API docs: http://127.0.0.1:8000/docs

# 4. Start Streamlit frontend (Terminal 2)
BACKEND_URL=http://127.0.0.1:8000 streamlit run frontend/app.py --server.port 8501
# UI: http://127.0.0.1:8501
```
