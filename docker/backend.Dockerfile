FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Use lightweight runtime requirements (offloads embeddings/reranking to HF Inference API via HF_API_TOKEN)
# so the backend fits comfortably inside Render's 512 MB free tier without OOM crashes.
COPY backend/requirements-render.txt ./requirements.txt

RUN pip install --upgrade pip \
    && pip install -r requirements.txt

COPY backend/ ./

EXPOSE 8000

CMD ["sh", "-c", "python -m scripts.ensure_pgvector && alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
