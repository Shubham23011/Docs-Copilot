
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.services.embedding_service import generate_embeddings


RRF_K = 60
CANDIDATE_MULTIPLIER = 4
MAX_CANDIDATES = 100
MIN_SEMANTIC_SIMILARITY = 0.25


def search_similar_chunks(
    query: str,
    organization_id: UUID,
    db: Session,
    top_k: int = 5,
    candidate_limit: int | None = None,
) -> list[dict]:
    """
    Retrieve relevant chunks using hybrid semantic and keyword search.

    Results from both retrieval methods are combined using
    Reciprocal Rank Fusion (RRF).
    """

    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")

    if candidate_limit is not None and not top_k <= candidate_limit <= 100:
        raise ValueError("candidate_limit must be between top_k and 100.")

    candidate_k = min(
        max(top_k * CANDIDATE_MULTIPLIER, candidate_limit or 0),
        MAX_CANDIDATES,
    )

    # --------------------------------------------------
    # 1. SEMANTIC SEARCH
    # --------------------------------------------------

    query_embedding = generate_embeddings([query])[0]

    distance = DocumentChunk.embedding.cosine_distance(
        query_embedding
    ).label("distance")

    semantic_statement = (
        select(
            DocumentChunk,
            Document.name.label("document_name"),
            distance,
        )
        .join(
            Document,
            (Document.id == DocumentChunk.document_id)
            & (Document.organization_id == DocumentChunk.organization_id),
        )
        .where(
            DocumentChunk.organization_id == organization_id,
            Document.organization_id == organization_id,
            DocumentChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(candidate_k)
    )

    semantic_results = db.execute(semantic_statement).all()

    # --------------------------------------------------
    # 2. KEYWORD SEARCH
    # --------------------------------------------------

    search_query = func.websearch_to_tsquery(
        "english",
        " OR ".join(
            term
            for term in query.split()
            if term.strip()
        ),
    )

    keyword_rank = func.ts_rank_cd(
        DocumentChunk.search_vector,
        search_query,
    ).label("keyword_rank")

    keyword_statement = (
        select(
            DocumentChunk,
            Document.name.label("document_name"),
            keyword_rank,
        )
        .join(
            Document,
            (Document.id == DocumentChunk.document_id)
            & (Document.organization_id == DocumentChunk.organization_id),
        )
        .where(
            DocumentChunk.organization_id == organization_id,
            Document.organization_id == organization_id,
            DocumentChunk.search_vector.op("@@")(search_query),
        )
        .order_by(keyword_rank.desc())
        .limit(candidate_k)
    )

    keyword_results = db.execute(keyword_statement).all()

    # --------------------------------------------------
    # 3. RECIPROCAL RANK FUSION
    # --------------------------------------------------

    fused_results = {}

    def add_result(
        chunk,
        document_name: str,
        rank: int,
        retrieval_type: str,
        score: float,
    ) -> None:
        chunk_id = chunk.id

        if chunk_id not in fused_results:
            fused_results[chunk_id] = {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "document_name": document_name,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "similarity_score": None,
                "retrieval_score": 0.0,
                "semantic_similarity": None,
                "keyword_rank": None,
                "retrieval_methods": [],
            }

        result = fused_results[chunk_id]

        result["retrieval_score"] += 1.0 / (RRF_K + rank)

        if retrieval_type == "semantic":
            result["semantic_similarity"] = round(
                1 - score,
                4,
            )
            result["similarity_score"] = round(
                1 - score,
                4,
            )
        else:
            result["keyword_rank"] = round(score, 6)

        if retrieval_type not in result["retrieval_methods"]:
            result["retrieval_methods"].append(retrieval_type)

    # Semantic results: filter low-similarity candidates.
    for rank, (chunk, document_name, cosine_distance) in enumerate(
        semantic_results,
        start=1,
    ):
        semantic_similarity = 1 - float(cosine_distance)

        if semantic_similarity < MIN_SEMANTIC_SIMILARITY:
            continue

        add_result(
            chunk=chunk,
            document_name=document_name,
            rank=rank,
            retrieval_type="semantic",
            score=cosine_distance,
        )


    # Keyword results: retain matching candidates without semantic filtering.
    for rank, (chunk, document_name, keyword_score) in enumerate(
        keyword_results,
        start=1,
    ):
        add_result(
            chunk=chunk,
            document_name=document_name,
            rank=rank,
            retrieval_type="keyword",
            score=keyword_score,
        )

    # --------------------------------------------------
    # 4. FINAL RANKING
    # --------------------------------------------------

    ranked_results = sorted(
        fused_results.values(),
        key=lambda item: item["retrieval_score"],
        reverse=True,
    )

    return ranked_results[:candidate_limit or top_k]
