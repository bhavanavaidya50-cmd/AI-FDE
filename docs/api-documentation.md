# ALUMNX AI — API Documentation

Base URL: `http://localhost:8000/api` (interactive OpenAPI docs at `/docs`).

## Authentication
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | Public | Create user account (`full_name`, `email`, `password`). Returns JWT bearer token. |
| `POST` | `/auth/login` | Public | Authenticate user and receive JWT bearer token. |
| `GET` | `/auth/me` | Bearer | Return authenticated user profile. |

## Chat & Conversations
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/chat` | Bearer | Execute grounded RAG chat turn with memory, category classification, AI sentiment, and token tracking. Supports `regenerate: true`. |
| `GET` | `/conversations` | Bearer | List authenticated user's conversations with message/token/cost summaries. |
| `GET` | `/conversations/{id}` | Bearer | Load full message history, citations, feedback, and token breakdown. |
| `PATCH` | `/conversations/{id}` | Bearer | Rename a conversation. |
| `DELETE` | `/conversations/{id}` | Bearer | Permanently delete a conversation owned by the user. |

## Resume Processing
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/resume` | Bearer | List user's uploaded resumes and extracted profiles. |
| `POST` | `/resume/upload` | Bearer | Upload PDF/DOCX (`multipart/form-data`, max 5 MB). Validates magic bytes and parses in memory. |
| `GET` | `/resume/{id}` | Bearer | Fetch structured resume profile and AI analysis. |
| `POST` | `/resume/{id}/analyze` | Bearer | Run grounded Gemini resume analysis and track tokens. |
| `DELETE` | `/resume/{id}` | Bearer | Delete a resume record owned by the user. |

## Jobs & Alumnx MCP
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/jobs/search` | Bearer | Discover and invoke `search_jobs_by_keyword` on Alumnx MCP, then apply 6-factor ranking. |
| `POST` | `/jobs/recommendations` | Bearer | Discover and invoke `search_jobs_by_resume` on Alumnx MCP, rank, filter, and persist results. |

## Feedback
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/feedback` | Bearer | Submit or update explicit Human Provided feedback (`happy`, `neutral`, `not_happy`, optional `comment`). |

## Analytics
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/analytics/overview` | Bearer | KPI totals and conversations over time. Supports `start_date`, `end_date`. |
| `GET` | `/analytics/categories` | Bearer | Query category counts and percentages. |
| `GET` | `/analytics/sentiment` | Bearer | Separated AI-evaluated sentiment vs Human-provided feedback comparison. |
| `GET` | `/analytics/feedback` | Bearer | Human feedback distribution and recent entries. |
| `GET` | `/analytics/tokens` | Bearer | Input/output token totals by stage, date, and conversation. |
| `GET` | `/analytics/conversations` | Bearer | Conversation analytics table with date and category filters. |

## System & Health
| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Service health, DB dialect, integration configuration flags, KB chunk count. |
| `GET` | `/system/status` | Bearer | Detailed configuration status (no secrets leaked). |
| `POST` | `/system/kb/reindex` | Admin | Rebuild local FAISS/BM25 index from local KB file. |
| `POST` | `/system/kb/sync` | Admin | Fetch latest export from configured Google Doc URL and re-index. |
