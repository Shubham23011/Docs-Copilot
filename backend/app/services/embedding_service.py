
import math
import time
from functools import lru_cache

import httpx

from app.core.config import settings
from app.services.hf_inference import post_hf_inference


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
HF_EMBEDDING_BATCH_SIZE = 32
GEMINI_EMBEDDING_BATCH_SIZE = 64
EMBEDDING_DIMENSION = 384
GEMINI_BATCH_EMBED_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
)


@lru_cache(maxsize=1)
def get_embedding_model():
    """Load the local embedding model once and reuse it."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is not installed. Set GEMINI_API_KEY or HF_API_TOKEN for remote embeddings."
        ) from exc

    return SentenceTransformer(MODEL_NAME)


def _normalize_embedding(raw_vector: list) -> list[float]:
    if not raw_vector:
        raise RuntimeError("Hugging Face returned an empty embedding vector.")

    # Mean-pool token embeddings if a 2D token matrix was returned for one text.
    if isinstance(raw_vector[0], list):
        token_count = len(raw_vector)
        dim = len(raw_vector[0])
        vector = [
            sum(float(token[i]) for token in raw_vector) / token_count
            for i in range(dim)
        ]
    else:
        vector = [float(value) for value in raw_vector]

    if len(vector) != EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"Expected {EMBEDDING_DIMENSION}-dim embedding, got {len(vector)}."
        )

    norm = math.sqrt(sum(value * value for value in vector))
    if norm > 0:
        vector = [value / norm for value in vector]

    return vector


def _generate_hf_embeddings(texts: list[str]) -> list[list[float]]:
    all_embeddings: list[list[float]] = []

    for start in range(0, len(texts), HF_EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + HF_EMBEDDING_BATCH_SIZE]
        payload = post_hf_inference(
            settings.HF_EMBEDDING_MODEL,
            {"inputs": batch},
            task="feature-extraction",
            timeout=30.0,
        )

        if not isinstance(payload, list) or len(payload) != len(batch):
            raise RuntimeError(
                "Hugging Face inference returned an unexpected embedding response."
            )

        all_embeddings.extend(_normalize_embedding(item) for item in payload)

    return all_embeddings


def _generate_gemini_embeddings(texts: list[str]) -> list[list[float]]:
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required for Gemini embeddings.")

    url = GEMINI_BATCH_EMBED_URL.format(model=settings.GEMINI_EMBEDDING_MODEL)
    headers = {"x-goog-api-key": api_key}
    model_name = f"models/{settings.GEMINI_EMBEDDING_MODEL}"
    all_embeddings: list[list[float]] = []

    for start in range(0, len(texts), GEMINI_EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + GEMINI_EMBEDDING_BATCH_SIZE]
        body = {
            "requests": [
                {
                    "model": model_name,
                    "outputDimensionality": EMBEDDING_DIMENSION,
                    "content": {"parts": [{"text": text}]},
                }
                for text in batch
            ]
        }

        payload = None
        for attempt in range(3):
            response = httpx.post(url, json=body, headers=headers, timeout=30.0)
            if response.status_code in (429, 503) and attempt < 2:
                time.sleep(2.0 * (attempt + 1))
                continue

            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                if status_code in (400, 401, 403):
                    raise ValueError(
                        f"Gemini Embedding API rejected request (HTTP {status_code}). Check GEMINI_API_KEY."
                    ) from exc
                if status_code == 429:
                    raise ValueError(
                        "Gemini Embedding API rate limit reached (HTTP 429). Please retry shortly."
                    ) from exc
                raise RuntimeError(
                    f"Gemini Embedding API returned HTTP {status_code}."
                ) from exc

            payload = response.json()
            break

        items = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(items, list) or len(items) != len(batch):
            raise RuntimeError("Gemini Embedding API returned an unexpected response.")

        for item in items:
            values = item.get("values") if isinstance(item, dict) else None
            all_embeddings.append(_normalize_embedding(values))

    return all_embeddings


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate normalized embeddings for a list of text chunks."""

    if not texts:
        return []

    if settings.use_remote_gemini_embeddings:
        return _generate_gemini_embeddings(texts)

    if settings.use_remote_hf_inference:
        return _generate_hf_embeddings(texts)

    model = get_embedding_model()

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    return embeddings.tolist()
