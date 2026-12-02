# Docs Copilot

**An AI-powered, multi-tenant documentation knowledge discovery platform built with FastAPI, React, PostgreSQL (`pgvector`), and Retrieval-Augmented Generation (RAG).**

Docs Copilot lets organizations ingest documentation from web URLs, uploaded files (`.pdf`, `.txt`, `.md`, `.docx`, `.csv`, `.xlsx`, `.pptx`), and pasted notes, then ask questions in a real-time streaming chat interface grounded strictly in retrieved sources.

---

## Key Features

- **Multi-Source Document Ingestion**
  - **Web URLs:** Ingest single URLs or bulk batches (up to 20 URLs) with SSRF validation.
  - **File Uploads:** Drag-and-drop or multi-select up to 10 files at once (max `50 MB` per file, up to `500` PDF pages) across **`.pdf`**, **`.txt`**, **`.md`**, **`.docx`**, **`.csv`**, **`.xlsx`**, and **`.pptx`**.
  - **Paste Text / Notes:** Directly ingest meeting notes, runbooks, or Markdown snippets without creating a file.
- **Format-Aware Extraction & Chunking**
  - Strips repeated running headers/footers on multi-page PDFs.
  - Converts `.csv` and `.xlsx` rows into self-contained `Header: Value` records (with sheet context) and `.pptx` slides into structured slide + speaker-note blocks.
  - Preserves fenced code blocks and line boundaries during chunking.
- **Hybrid RAG Pipeline**
  - Conversation-aware query rewriting.
  - Hybrid semantic (`pgvector` cosine similarity with `all-MiniLM-L6-v2`) + PostgreSQL full-text (`TSVECTOR`) search fused via Reciprocal Rank Fusion (RRF).
  - Cross-Encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`), relevance threshold filtering, and sentence deduplication.
  - Grounded generation via Groq (`ChatGroq`) with automatic primary-to-fallback model failover.
- **Real-Time Streaming Responses (SSE)**
  - Incremental token-by-token streaming over Server-Sent Events (`/api/v1/conversations/{conversation_id}/messages/stream`), rendering GitHub-Flavored Markdown tables and citations live.
- **Multi-Tenant Auth, Team Invitations & Sign-Up**
  - JWT authentication with Argon2 password hashing and strict organization-level isolation.
  - Admin-only **Team Invites** UI to generate one-time invitation tokens and shareable `/?invite=...` sign-up links, plus an invitation registration flow on the login screen.
  - Responsive desktop & mobile layout (slide-out navigation drawer on small screens) with light and dark theme support.

---

## Technology Stack

| Component | Technologies |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, `react-markdown`, `remark-gfm` |
| Backend | Python 3.12, FastAPI, Pydantic Settings, SQLAlchemy 2 |
| Database & Vector Search | PostgreSQL, `pgvector`, `TSVECTOR`, Alembic |
| Embeddings & Reranking | `sentence-transformers` (`all-MiniLM-L6-v2`, `ms-marco-MiniLM-L-6-v2`) locally, or remote `GEMINI_API_KEY` / `HF_API_TOKEN` |
| Document Parsers | `pypdf`, `python-docx`, `openpyxl`, `python-pptx`, `beautifulsoup4` |
| LLM Provider | Groq (`langchain-groq`) |
| Authentication | JWT (`PyJWT`), Argon2 (`pwdlib` / `argon2-cffi`) |
| Deployment & Testing | Docker, Nginx, Render (`render.yaml`), `pytest` |

---

## Architecture

```text
                  User (React + TypeScript)
                             |
                REST API + SSE Streaming
                             |
                             v
                      FastAPI Backend
                             |
        +--------------------+--------------------+
        |                    |                    |
        v                    v                    v
  Auth & Invites        Ingestion               RAG Chat
  (JWT, Roles)      (URL / Files / Text)    (Rewrite -> Hybrid RRF
                             |               -> Cross-Encoder Rerank
                             v               -> Groq SSE Stream)
                     Chunk + Embed                |
                             |                    |
                             +---------+----------+
                                       |
                                       v
                            PostgreSQL + pgvector
```

---

## Project Structure

```text
docs-copilot/
├── backend/
│   ├── alembic/                  # Database migrations
│   ├── app/
│   │   ├── api/v1/endpoints/     # Auth, users, invitations, documents, search, conversations, messages
│   │   ├── core/                 # Settings, auth dependencies, password/JWT security
│   │   ├── db/                   # SQLAlchemy base, session, ORM models
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Ingestion, file loaders, chunker, retrieval, reranking, HF/Gemini inference, LLM
│   │   └── main.py               # FastAPI app, CORS, health & /auth/me endpoints
│   ├── scripts/
│   │   ├── bootstrap_admin.py    # Create initial organization & admin user
│   │   └── ensure_pgvector.py    # Enable pgvector extension before migrations
│   ├── tests/                    # pytest unit & API tests
│   ├── alembic.ini
│   ├── requirements.txt          # Full local dev dependencies (includes local PyTorch models)
│   ├── requirements-render.txt   # Slim Render dependencies (no PyTorch; fits 512 MB free tier)
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/                  # Fetch & SSE streaming clients
│   │   ├── context/              # AuthContext, ThemeContext
│   │   ├── pages/                # LoginPage, ChatPage, DocumentsPage, InvitationsPage
│   │   └── types/                # TypeScript domain models
│   ├── package.json
│   └── .env.example
├── docker/
│   ├── backend.Dockerfile        # Slim Python runtime + Alembic + Uvicorn (requirements-render.txt)
│   ├── frontend.Dockerfile       # Multi-stage Node build -> Nginx Alpine
│   └── frontend-nginx.conf.template
├── docker-compose.yml            # Local Postgres (pgvector) + backend + frontend
├── render.yaml                   # Render Blueprint specification
└── README.md
```

---

## Local Development Setup

### Prerequisites

- Python 3.12
- Node.js (v20+) and npm
- PostgreSQL with the `pgvector` extension
- Groq API key

### 1. Clone the repository

```bash
git clone https://github.com/Shubham23011/Docs-Copilot.git
cd Docs-Copilot
```

### 2. Configure PostgreSQL

Create a PostgreSQL database named `docs_copilot` and enable `pgvector`:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### 3. Configure & start the backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`:

```env
APP_NAME=Docs Copilot
DATABASE_URL=postgresql://username:password@localhost:5432/docs_copilot
CORS_ORIGINS=http://localhost:5173
GROQ_API_KEY=your_groq_api_key_here
GROQ_PRIMARY_MODEL=openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=openai/gpt-oss-20b
JWT_SECRET_KEY=replace_with_a_random_secret_at_least_32_characters
```

Run migrations, create an initial admin user, and start the API server:

```powershell
python -m scripts.ensure_pgvector
alembic upgrade head
python -m scripts.bootstrap_admin --org-name "My Organization" --email "admin@company.com" --password "YourStrongPassword123"
uvicorn app.main:app --reload
```

- API: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

### 4. Configure & start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

- Frontend: `http://localhost:5173`
- Defaults to `http://localhost:8000/api/v1` (override via `frontend/.env` using `VITE_API_BASE_URL`).

---

## Docker & Render Deployment

### Option 1: Local Docker Compose

Ensure `GROQ_API_KEY` is exported in your shell (or placed in a root `.env` file), then run:

```bash
docker compose up --build
```

- Frontend: `http://localhost`
- Backend API: `http://localhost:8000`
- Bootstrap an admin user inside the running backend container:

```bash
docker compose exec backend python -m scripts.bootstrap_admin --org-name "My Organization" --email "admin@company.com" --password "YourStrongPassword123"
```

### Option 2: Render (Docker Web Services + Neon PostgreSQL)

1. **Database (`pgvector`):** Create a PostgreSQL database (for example on [Neon](https://neon.tech) or Render PostgreSQL) and copy the direct `postgresql://...` connection string.
2. **Backend Web Service (`docs-copilot-api`):**
   - **Runtime:** `Docker`
   - **Root Directory:** *(leave blank)*
   - **Dockerfile Path:** `docker/backend.Dockerfile`
   - **Health Check Path:** `/health`
   - **Instance Type:** `Free` (`512 MB RAM`) works cleanly because [backend.Dockerfile](docker/backend.Dockerfile) installs slim dependencies (`requirements-render.txt`) and offloads embeddings via `GEMINI_API_KEY` (or `HF_API_TOKEN`).
   - **Environment Variables:** `DATABASE_URL`, `GROQ_API_KEY`, `GEMINI_API_KEY` (free Google AI Studio key for 384-dim embeddings), `GROQ_PRIMARY_MODEL`, `GROQ_FALLBACK_MODEL`, `JWT_SECRET_KEY`, and `CORS_ORIGINS` (set to your frontend URL once deployed).
3. **Frontend Web Service (`docs-copilot-web`):**
   - **Runtime:** `Docker`
   - **Root Directory:** *(leave blank)*
   - **Dockerfile Path:** `docker/frontend.Dockerfile`
   - **Health Check Path:** `/health`
   - **Environment Variable (set before build):** `VITE_API_BASE_URL=https://<your-backend>.onrender.com/api/v1`
4. **Update CORS & Bootstrap Admin:**
   - Set `CORS_ORIGINS=https://<your-frontend>.onrender.com` on `docs-copilot-api`.
   - Seed your first admin account via Render Shell (paid plans) or directly from your local machine against the cloud `DATABASE_URL` (for Render Free tier):

   ```powershell
   cd backend
   $env:DATABASE_URL = "postgresql://..."
   .\venv\Scripts\python.exe -m scripts.bootstrap_admin --org-name "My Organization" --email "admin@company.com" --password "YourStrongPassword123"
   Remove-Item Env:DATABASE_URL
   ```

*(You can also deploy directly from [render.yaml](render.yaml) via **New → Blueprint** in Render.)*

---

## Running Tests & Checks

From `backend/`:

```bash
python -m pytest tests/ -v
```

From `frontend/`:

```bash
npm run build
npm run lint
```

---

## API Overview

All application endpoints are mounted under `/api/v1` (alongside `/` and `/health`):

- **Auth:** `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- **Invitations & Users:** `GET /api/v1/invitations`, `POST /api/v1/invitations`, `POST /api/v1/users`
- **Documents:** `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `DELETE /api/v1/documents/{id}`, `POST /api/v1/documents/ingest`, `POST /api/v1/documents/ingest/bulk`, `POST /api/v1/documents/ingest/files`, `POST /api/v1/documents/ingest/text`
- **Search:** `POST /api/v1/search`
- **Conversations & Messages:** `GET /api/v1/conversations`, `POST /api/v1/conversations`, `DELETE /api/v1/conversations/{id}`, `GET /api/v1/conversations/{id}/messages`, `POST /api/v1/conversations/{id}/messages`, `POST /api/v1/conversations/{id}/messages/stream`

---

## Security Notes

- Keep `.env` files, `GROQ_API_KEY`, `DATABASE_URL`, and `JWT_SECRET_KEY` out of version control.
- Always configure `CORS_ORIGINS` strictly to your deployed frontend origin(s) in production.

## Future Enhancements

- OCR support for scanned PDFs and image uploads.
- Sitemap / recursive docs-portal crawler and `.zip` archive ingestion.
- LangSmith tracing integration for per-stage RAG latency and quality observability.
- Persisting cited chunk sources per message across conversation reloads.

---

**Docs Copilot** — Making documentation easier to search, understand, and interact with.
