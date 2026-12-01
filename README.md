# Docs Copilot

**An AI-powered, multi-tenant documentation knowledge discovery platform built with FastAPI, React, PostgreSQL, and Retrieval-Augmented Generation (RAG).**

Docs Copilot allows users to ingest documentation from URLs and interact with its content through an AI-powered conversational interface. It combines semantic retrieval, hybrid search, reranking, and contextual compression to generate context-grounded answers.

## Key Features

- **URL-based Document Ingestion:** Fetch and process documentation from web URLs.
- **Document Processing:** Extract content, split documents into manageable chunks, and generate embeddings.
- **Hybrid Retrieval:** Combine semantic vector search and keyword-based retrieval.
- **RAG Pipeline:** Use query rewriting, Reciprocal Rank Fusion (RRF), cross-encoder reranking, and contextual compression.
- **AI-Powered Conversations:** Generate responses grounded in retrieved documentation using Groq-hosted language models.
- **Authentication:** JWT-based authentication and password hashing.
- **Multi-Tenant Architecture:** Organization-level data isolation.
- **Conversation Management:** Maintain conversations and message history.
- **Database Migrations:** Manage schema changes using Alembic.

## Technology Stack

| Component | Technologies |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQLAlchemy |
| Vector Search | pgvector |
| Migrations | Alembic |
| LLM Provider | Groq |
| Retrieval | Hybrid Search, RRF, Cross-Encoder Reranking |
| Authentication | JWT, Argon2 |
| Testing | pytest |

## Architecture

```text
                  User
                   |
                   v
          React + TypeScript
                   |
              REST API
                   |
                   v
             FastAPI Backend
                   |
        +----------+----------+
        |          |          |
        v          v          v
   Authentication  RAG     Conversations
        |          |
        |          v
        |    Query Rewriting
        |          |
        |          v
        |    Hybrid Retrieval
        |          |
        |          v
        |    RRF + Reranking
        |          |
        |          v
        |    Context Compression
        |          |
        |          v
        |       Groq LLM
        |          |
        +----------+
                   |
                   v
          PostgreSQL + pgvector
```

## Project Structure

```text
docs-copilot/
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── ingestion/
│   │   ├── retrieval/
│   │   ├── schemas/
│   │   └── services/
│   ├── alembic/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── context/
│   │   ├── pages/
│   │   └── types/
│   ├── package.json
│   └── .env.example
│
├── docker/
├── evaluation/
├── docker-compose.yml
└── README.md
```

## Prerequisites

- Python 3.12
- Node.js and npm
- PostgreSQL with the pgvector extension
- Groq API key

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/docs-copilot.git
cd docs-copilot
```

### 2. Configure the backend

```bash
cd backend
python -m venv venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create the environment file:

```powershell
Copy-Item .env.example .env
```

Configure the following variables in `backend/.env`:

```env
APP_NAME=Docs Copilot
DATABASE_URL=postgresql://username:password@localhost:5432/docs_copilot
GROQ_API_KEY=your_groq_api_key
GROQ_PRIMARY_MODEL=openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=openai/gpt-oss-20b
JWT_SECRET_KEY=your_random_secret_at_least_32_characters
```

Replace the database credentials, Groq API key, and JWT secret with your own values.

### 3. Configure PostgreSQL

Create a PostgreSQL database named `docs_copilot`.

Ensure that the pgvector extension is installed and enabled in the database:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### 4. Run database migrations

From the `backend` directory:

```bash
alembic upgrade head
```

### 5. Start the backend

From the `backend` directory:

```bash
uvicorn app.main:app --reload
```

The backend API will be available at:

`http://localhost:8000`

Interactive API documentation:

`http://localhost:8000/docs`

Health endpoint:

`http://localhost:8000/health`

### 6. Start the frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at:

`http://localhost:5173`

The frontend uses `http://localhost:8000/api/v1` as its default API base URL. To override it, create a frontend `.env` file containing:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

## Running Tests

From the backend directory, activate the virtual environment and run:

```bash
python -m pytest tests/ -v
```

## API Overview

The backend exposes versioned REST API endpoints under `/api/v1`.

The API includes functionality for:

- Authentication
- Document ingestion and management
- Search
- Conversations and messages
- User management
- Invitations

Visit `/docs` while the backend is running to explore the available endpoints.

## Security Notes

- Keep API keys, database credentials, and JWT secrets out of version control.
- Use `.env` files for local configuration.
- Do not commit production credentials or private configuration files.

## Future Enhancements

- Support for additional document formats such as PDF, Markdown, and plain text.
- Further improvements to retrieval evaluation and response quality.
- Expanded deployment and observability capabilities.

---

**Docs Copilot** — Making documentation easier to search, understand, and interact with.
