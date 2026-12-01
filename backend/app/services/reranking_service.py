import logging
import math
from functools import lru_cache

from app.core.config import settings
from app.services.hf_inference import post_hf_inference


logger = logging.getLogger(__name__)
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def get_reranker():
    """Load and cache the local Cross-Encoder model."""
    try:
        from sentence_transformers import CrossEncoder
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is not installed. Set HF_API_TOKEN for remote inference."
        ) from exc

    return CrossEncoder(RERANKER_MODEL)


def _probability_to_logit(score: float) -> float:
    clamped = min(max(score, 1e-6), 1.0 - 1e-6)
    return math.log(clamped / (1.0 - clamped))


def _parse_hf_rerank_score(entry: object) -> float:
    if isinstance(entry, dict) and isinstance(entry.get("score"), (int, float)):
        return _probability_to_logit(float(entry["score"]))
    if isinstance(entry, list) and entry:
        return _parse_hf_rerank_score(entry[0])
    if isinstance(entry, (int, float)):
        return float(entry)
    raise ValueError("Unexpected Hugging Face reranker output entry.")


def _fallback_rrf_order(chunks: list[dict], top_k: int) -> list[dict]:
    fallback_chunks = []
    for chunk in chunks[:top_k]:
        fallback_chunk = chunk.copy()
        fallback_chunk.setdefault("rerank_score", None)
        fallback_chunks.append(fallback_chunk)
    return fallback_chunks


def _rerank_with_hf(query: str, chunks: list[dict], top_k: int) -> list[dict]:
    try:
        payload = post_hf_inference(
            settings.HF_RERANKER_MODEL,
            {
                "inputs": [
                    {"text": query, "text_pair": chunk["content"]}
                    for chunk in chunks
                ]
            },
            timeout=15.0,
            max_retries=1,
        )

        if not isinstance(payload, list) or len(payload) != len(chunks):
            raise ValueError("Unexpected Hugging Face reranker response length.")

        reranked_chunks = []
        for chunk, raw_score in zip(chunks, payload):
            reranked_chunk = chunk.copy()
            reranked_chunk["rerank_score"] = _parse_hf_rerank_score(raw_score)
            reranked_chunks.append(reranked_chunk)

        reranked_chunks.sort(
            key=lambda item: item["rerank_score"],
            reverse=True,
        )
        return reranked_chunks[:top_k]

    except Exception as exc:
        logger.warning(
            "Remote Hugging Face reranking unavailable (%s); using hybrid RRF order.",
            exc,
        )
        return _fallback_rrf_order(chunks, top_k)


def rerank_chunks(
    query: str,
    chunks: list[dict],
    top_k: int = 5,
) -> list[dict]:
    """
    Rerank retrieved chunks using Cross-Encoder relevance scores.
    """

    if not chunks:
        return []

    if not query or not query.strip():
        raise ValueError("Reranking query cannot be empty.")

    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")

    if settings.use_remote_gemini_embeddings:
        if settings.HF_API_TOKEN.strip():
            return _rerank_with_hf(query, chunks, top_k)
        return _fallback_rrf_order(chunks, top_k)

    if settings.use_remote_hf_inference:
        return _rerank_with_hf(query, chunks, top_k)

    reranker = get_reranker()

    pairs = [
        (query, chunk["content"])
        for chunk in chunks
    ]

    scores = reranker.predict(pairs)

    reranked_chunks = []

    for chunk, score in zip(chunks, scores):
        reranked_chunk = chunk.copy()
        reranked_chunk["rerank_score"] = float(score)
        reranked_chunks.append(reranked_chunk)

    reranked_chunks.sort(
        key=lambda item: item["rerank_score"],
        reverse=True,
    )

    return reranked_chunks[:top_k]
