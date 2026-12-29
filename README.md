# ALUMNX AI — Intelligent Career Assistant

**Subtitle:** Your Intelligent Career Assistant  
**Built for:** Alumnx AI Labs — AI FDE Talent Hunt

---

## 1. Project Overview
ALUMNX AI is a full-stack, production-oriented conversational career assistant that combines:
- **Scope 1:** A grounded Knowledge Base RAG chatbot powered by the official Alumnx AI Labs Knowledge Base, Google Gemini API, hybrid SentenceTransformers + FAISS + BM25 retrieval, persistent conversation memory, and per-stage token/cost tracking.
- **Scope 2:** Secure PDF/DOCX resume parsing, Gemini-powered resume analysis, read-only Alumnx Jobs MCP integration (`search_jobs_by_keyword` and `search_jobs_by_resume`), and a transparent 6-factor job ranking engine.
- **Scope 3:** A real-time Recharts Analytics Dashboard powered by live database records, strictly separating **Human Provided** feedback from **AI Evaluated** sentiment.

## 2. Problem Statement
Learners exploring AI and Forward Deployed Engineering programs need trustworthy answers without AI hallucinations, honest feedback on their resumes against real job openings, and operational visibility into conversation quality, user satisfaction, token consumption, and API costs.

## 3. Features
- **Grounded Conversational AI:** Strict system prompt preventing hallucinated fees, cohorts, eligibility, founder info, placement stats, or success stories. Inline expandable citations link directly to the source Google Doc.
- **WhatsApp-Inspired Chat UX:** Right/left chat bubbles, timestamps, latency, typing indicator, Enter-to-send / Shift+Enter newline, copy & regenerate actions, suggested questions, and human feedback modal.
- **Persistent Conversation Memory:** Full database storage across sessions with create, rename, reopen, and delete operations.
- **Token & Cost Telemetry:** Tracks `query_processing`, `embedding_generation`, `retrieval`, `llm_generation`, `sentiment_evaluation`, and `resume_analysis`. Uses configurable pricing rates from `.env` and never invents rates.
- **Resume Parsing & Analysis:** PyMuPDF & python-docx in-memory parsing with extension, size, and magic-byte validation. Structured extraction of skills, languages, frameworks, education, qualifications, experience, internships, projects, and certifications.
- **Alumnx Jobs MCP Integration:** Dynamically discovers tools and input schemas over Streamable HTTP / SSE / JSON-RPC, enforces a strict read-only allowlist (blocking `post_job`), and ranks returned listings across 6 weighted factors.
- **Analytics Dashboard:** 7 KPI cards, 8 Recharts visualizations, date & category filters, and a conversation analytics table.
- **Role-Based Security:** JWT authentication, bcrypt password hashing, per-user tenant isolation, admin-only KB re-indexing/sync, rate limiting, security headers, and prompt-injection delimiters.

## 4. Technology Stack
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide React, Recharts, React Router, TanStack Query
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, JWT (`PyJWT`), `bcrypt`
- **AI & RAG:** Google Gemini API (`google-genai`), Sentence Transformers (`all-MiniLM-L6-v2`), FAISS (`faiss-cpu`), BM25 (`rank-bm25`)
- **Resume Parsing:** PyMuPDF (`fitz`), `python-docx`
- **MCP Client:** Official `mcp` Python SDK (Streamable HTTP + SSE) with HTTP JSON-RPC fallback
- **Database:** Supabase PostgreSQL (SQLAlchemy ORM + SQL schema migration script; local SQLite fallback for offline tests)
- **Deployment:** Vercel (frontend) & Render (backend via `render.yaml`)

## 5. System Architecture

```text
User
  |
React Frontend
  |
FastAPI Backend
  |
AI Agent Orchestrator
  |
  |-- Knowledge Base RAG
  |-- Gemini API
  |-- Conversation Memory
  |-- Resume Parser
  |-- Alumnx MCP Job Search
  |-- Sentiment Analysis
  |-- Token and Cost Tracker
  |
Supabase PostgreSQL
```

See [docs/architecture.md](docs/architecture.md) and [docs/api-documentation.md](docs/api-documentation.md) for details.

## 6. Installation Instructions

### Backend
```bash
cd alumnx-ai/backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### Frontend
```bash
cd alumnx-ai/frontend
npm install
```

## 7. Environment Variables
Copy `.env.example` to `alumnx-ai/backend/.env` (or project root `.env`) and fill in your credentials:
- `JWT_SECRET_KEY`: Random secret string for signing JWT tokens
- `DATABASE_URL`: Supabase PostgreSQL connection string (leave blank only for local SQLite testing)
- `GEMINI_API_KEY`: Google Gemini API key
- `GEMINI_MODEL`: Defaults to `gemini-2.5-flash`
- `GEMINI_INPUT_PRICE_PER_1M_TOKENS` / `GEMINI_OUTPUT_PRICE_PER_1M_TOKENS`: Optional USD pricing rates (never invented)
- `ALUMNX_MCP_URL`: Your personal Alumnx Jobs MCP server URL (**never commit this**)
- `CORS_ORIGINS`: Comma-separated allowed frontend URLs
- `ADMIN_EMAIL` / `ADMIN_PASSWORD`: Optional bootstrap admin credentials

For the frontend (`alumnx-ai/frontend/.env`):
- `VITE_API_BASE_URL=http://localhost:8000/api` (or your deployed Render backend `/api` URL)

## 8. Database Setup & Migrations
1. Create a Supabase project and copy the **Session Pooler** (IPv4-compatible, port `5432`) PostgreSQL connection string into `DATABASE_URL` in `alumnx-ai/backend/.env`.
2. Run Alembic migrations from `alumnx-ai/backend`:
   ```bash
   alembic upgrade head
   ```
3. All 10 application tables (`users`, `conversations`, `messages`, `resume_uploads`, `resume_profiles`, `job_recommendations`, `token_usage`, `user_feedback`, `sentiment_analysis`, `query_categories`) plus `alembic_version` are created non-destructively (`checkfirst=True`).
4. In `APP_ENV=production`, silent SQLite fallback is disabled; `DATABASE_URL` is strictly required.

## 9. Gemini API Setup
1. Generate an API key in Google AI Studio.
2. Set `GEMINI_API_KEY` in `.env` and optionally `GEMINI_INPUT_PRICE_PER_1M_TOKENS` / `GEMINI_OUTPUT_PRICE_PER_1M_TOKENS` using official Google Gemini API pricing.
3. Restart the backend. The top bar status badge will turn green (`Gemini AI Active`).

## 10. Alumnx MCP Setup
1. Obtain your personal Alumnx Jobs MCP URL from the Talent Hunt portal.
2. Set `ALUMNX_MCP_URL=<your-personal-url>` in backend `.env` (or Render dashboard).
3. The backend discovers tools dynamically and only allows `search_jobs_by_keyword` and `search_jobs_by_resume`. `post_job` is strictly blocked.

## 11. Local Development
Start backend (terminal 1):
```bash
cd alumnx-ai/backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Start frontend (terminal 2):
```bash
cd alumnx-ai/frontend
npm run dev
```

Open `http://localhost:5173`. API docs are available at `http://localhost:8000/docs`.

## 12. Testing
Run backend automated tests (11 tests covering auth, RAG, token tracking, MCP allowlist/Markdown parsing, resume validation, analytics, and isolation):
```bash
cd alumnx-ai/backend
pytest -v
```

Verify frontend TypeScript & production build:
```bash
cd alumnx-ai/frontend
npm run build
```

## 13. Deployment
- **Backend (Render):** Push the repository to GitHub and deploy using [render.yaml](render.yaml). Set `APP_ENV=production`, `DATABASE_URL` (Supabase Session Pooler IPv4 URI), `GEMINI_API_KEY`, `ALUMNX_MCP_URL`, `CORS_ORIGINS` (your Vercel URL), and optional pricing/admin vars in Render's Environment settings. Run `alembic upgrade head` in the Render build/start step or shell.
- **Frontend (Vercel):** Import `alumnx-ai/frontend` as a Vercel project (`vercel.json` handles SPA routing). Set `VITE_API_BASE_URL` to `https://<your-render-service>.onrender.com/api`.

## 14. Security Considerations
- `.env` is excluded via `.gitignore`. Only `.env.example` with placeholders is committed.
- No Gemini API keys, Supabase service keys, DB passwords, or MCP URLs are ever exposed to the frontend.
- Uploaded resumes are verified by extension, magic bytes, and size limit, parsed in memory, and never exposed publicly.
- Prompt injection delimiters wrap all untrusted user, resume, and retrieved text.
