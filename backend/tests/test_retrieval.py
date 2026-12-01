from types import SimpleNamespace
import pytest
from app.services.retrieval_service import search_similar_chunks
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.answer_service import generate_rag_answer


@patch("app.services.answer_service.generate_response")
@patch("app.services.answer_service.search_similar_chunks")
@patch("app.services.answer_service.rewrite_query")
def test_no_relevant_chunks_returns_fallback(
    mock_rewrite,
    mock_search,
    mock_generate,
):
    mock_rewrite.return_value = "What is FastAPI?"
    mock_search.return_value = []

    result = generate_rag_answer(
        query="What is FastAPI?",
        organization_id=uuid4(),
        db=MagicMock(),
    )

    assert result["answer"] == (
        "I couldn't find relevant information in the available documents."
    )
    assert result["sources"] == []

    mock_generate.assert_not_called()


@patch("app.services.answer_service.generate_response")
@patch("app.services.answer_service.search_similar_chunks")
@patch("app.services.answer_service.rewrite_query")
def test_successful_rag_answer(
    mock_rewrite,
    mock_search,
    mock_generate,
):
    organization_id = uuid4()
    document_id = uuid4()
    chunk_id = uuid4()

    mock_rewrite.return_value = "FastAPI dependency injection"

    mock_search.return_value = [
        {
            "chunk_id": chunk_id,
            "document_id": document_id,
            "document_name": "FastAPI Documentation",
            "chunk_index": 0,
            "content": "FastAPI uses Depends for dependency injection.",
            "similarity_score": 0.85,
        }
    ]

    mock_generate.return_value = (
        "FastAPI uses Depends for dependency injection."
    )

    result = generate_rag_answer(
        query="What is dependency injection?",
        organization_id=organization_id,
        db=MagicMock(),
    )

    assert result["answer"] == (
        "FastAPI uses Depends for dependency injection."
    )

    assert len(result["sources"]) == 1
    assert result["sources"][0]["document_id"] == document_id
    assert result["sources"][0]["chunk_id"] == chunk_id
    assert result["sources"][0]["similarity_score"] == 0.85

    mock_generate.assert_called_once()


@patch("app.services.retrieval_service.generate_embeddings")
def test_retrieval_rejects_empty_query(mock_embeddings):
    with pytest.raises(ValueError, match="Search query cannot be empty"):
        search_similar_chunks(
            query="   ",
            organization_id=uuid4(),
            db=MagicMock(),
        )

    mock_embeddings.assert_not_called()


@patch("app.services.retrieval_service.generate_embeddings")
def test_retrieval_rejects_invalid_top_k(mock_embeddings):
    with pytest.raises(ValueError, match="top_k must be between 1 and 20"):
        search_similar_chunks(
            query="FastAPI dependencies",
            organization_id=uuid4(),
            db=MagicMock(),
            top_k=25,
        )

    mock_embeddings.assert_not_called()


@patch("app.services.retrieval_service.generate_embeddings")
def test_retrieval_filters_low_similarity_chunks(mock_embeddings):
    mock_embeddings.return_value = [[0.1] * 384]

    relevant_chunk = SimpleNamespace(
        id=uuid4(),
        document_id=uuid4(),
        chunk_index=0,
        content="FastAPI uses Depends for dependency injection.",
    )

    irrelevant_chunk = SimpleNamespace(
        id=uuid4(),
        document_id=uuid4(),
        chunk_index=1,
        content="Unrelated documentation content.",
    )

    mock_db = MagicMock()

    mock_db.execute.side_effect = [
        SimpleNamespace(
            all=lambda: [
                (relevant_chunk, "FastAPI Documentation", 0.15),
                (irrelevant_chunk, "Other Documentation", 0.85),
            ]
        ),
        SimpleNamespace(
            all=lambda: []
        ),
    ]

    results = search_similar_chunks(
        query="FastAPI dependencies",
        organization_id=uuid4(),
        db=mock_db,
    )

    assert len(results) == 1
    assert results[0]["chunk_id"] == relevant_chunk.id
    assert results[0]["similarity_score"] == 0.85


@patch("app.services.retrieval_service.generate_embeddings")
def test_retrieval_keeps_keyword_match_with_low_semantic_similarity(
    mock_embeddings,
):
    mock_embeddings.return_value = [[0.1] * 384]

    keyword_chunk = SimpleNamespace(
        id=uuid4(),
        document_id=uuid4(),
        chunk_index=0,
        content="FastAPI dependency injection documentation.",
    )

    mock_db = MagicMock()

    mock_db.execute.side_effect = [
        SimpleNamespace(
            all=lambda: [
                (keyword_chunk, "FastAPI Documentation", 0.90),
            ]
        ),
        SimpleNamespace(
            all=lambda: [
                (keyword_chunk, "FastAPI Documentation", 0.75),
            ]
        ),
    ]

    results = search_similar_chunks(
        query="FastAPI dependencies",
        organization_id=uuid4(),
        db=mock_db,
    )

    assert len(results) == 1
    assert results[0]["chunk_id"] == keyword_chunk.id
    assert results[0]["retrieval_methods"] == ["keyword"]
    assert results[0]["semantic_similarity"] is None
    assert results[0]["keyword_rank"] == pytest.approx(0.75)
