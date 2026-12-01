from functools import lru_cache

from sentence_transformers import CrossEncoder


RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


@lru_cache(maxsize=1)
def get_reranker() -> CrossEncoder:
    """Load and cache the Cross-Encoder model."""
    return CrossEncoder(RERANKER_MODEL)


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
