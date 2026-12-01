
import math
from functools import lru_cache

from app.core.config import settings
from app.services.hf_inference import post_hf_inference


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
HF_EMBEDDING_BATCH_SIZE = 32
EMBEDDING_DIMENSION = 384


@lru_cache(maxsize=1)
def get_embedding_model():
    """Load the local embedding model once and reuse it."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is not installed. Set HF_API_TOKEN for remote embeddings."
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


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Generate normalized embeddings for a list of text chunks."""

    if not texts:
        return []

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
