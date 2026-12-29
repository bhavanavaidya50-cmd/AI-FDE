# ALUMNX AI — System Architecture

## High-Level Flow

```text
User
  |
React Frontend (Vite + TypeScript + Tailwind + TanStack Query + Recharts)
  |
FastAPI Backend (REST APIs, JWT Auth, Rate Limiting, Security Headers)
  |
AI Agent Orchestrator
  |
  |-- Knowledge Base RAG (SentenceTransformers + FAISS + BM25 Hybrid)
  |-- Google Gemini API (google-genai SDK, strict grounding)
  |-- Conversation Memory (Persistent SQLAlchemy messages & titles)
  |-- Resume Parser (PyMuPDF + python-docx, in-memory validation)
  |-- Alumnx MCP Job Search (Read-only allowlist, transparent ranking)
  |-- Sentiment Analysis (AI Evaluated vs Human Provided Feedback)
  |-- Token and Cost Tracker (Per-stage usage & configurable pricing)
  |
Supabase PostgreSQL (SQLAlchemy ORM; SQLite fallback for offline tests)
```

## Security Boundaries
1. **Prompt Injection Defense**: Retrieved KB excerpts, conversation history, and uploaded resumes are explicitly delimited as untrusted data blocks with system-level override protection.
2. **Strict Hallucination Prevention**: The Gemini system instruction mandates using only approved Alumnx Knowledge Base content and explicitly refusing to invent fees, eligibility, cohorts, founder info, placement stats, or success stories.
3. **Read-Only MCP Allowlist**: `AlumnxMCPClient` only permits `search_jobs_by_keyword` and `search_jobs_by_resume`. `post_job` and other mutating tools are unconditionally blocked.
4. **Private Resume Processing**: PDF/DOCX uploads are verified by extension, magic bytes, and size limit (default 5 MB), parsed in memory, and never saved to public directories.
5. **Tenant Isolation & RBAC**: Users can only read or delete their own conversations, resumes, and feedback. Knowledge base sync/re-indexing and global analytics scope require the `admin` role.
6. **Transparent Costs & Metrics**: Token prices are loaded exclusively from environment variables (`GEMINI_INPUT_PRICE_PER_1M_TOKENS`, `GEMINI_OUTPUT_PRICE_PER_1M_TOKENS`). When unconfigured, costs are marked `Not configured` instead of inventing rates.

## Data Integrity
- 10 normalized relational tables with foreign keys, cascade rules, timestamps, and indexes.
- Human feedback (`user_feedback`) and AI-evaluated sentiment (`sentiment_analysis`) are stored in separate tables and surfaced separately in every chart and table.
