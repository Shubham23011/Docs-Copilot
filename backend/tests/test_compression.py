
from unittest.mock import MagicMock, patch
import pytest
from app.services.compression_service import compress_chunks


@patch("app.services.compression_service.get_reranker")
def test_compress_chunks_selects_relevant_sentences_and_preserves_metadata(
    mock_get_reranker,
):
    mock_reranker = MagicMock()
    mock_reranker.predict.return_value = [1.0, 3.0, 2.0]
    mock_get_reranker.return_value = mock_reranker

    original_content = (
        "FastAPI supports dependency injection for reusable components. "
        "Pydantic validates incoming request data automatically. "
        "Middleware can process requests before they reach endpoints."
    )

    chunk = {
        "chunk_id": "chunk-1",
        "document_name": "FastAPI Documentation",
        "content": original_content,
        "similarity_score": 0.85,
        "rerank_score": 5.2,
    }

    results = compress_chunks(
        query="How does FastAPI validate requests?",
        chunks=[chunk],
        max_sentences_per_chunk=2,
    )

    assert len(results) == 1
    assert results[0]["content"] == (
        "Pydantic validates incoming request data automatically. "
        "Middleware can process requests before they reach endpoints."
    )
    assert results[0]["original_content"] == original_content
    assert results[0]["chunk_id"] == "chunk-1"
    assert results[0]["document_name"] == "FastAPI Documentation"
    assert results[0]["similarity_score"] == 0.85
    assert results[0]["rerank_score"] == 5.2
    assert results[0]["compression_ratio"] < 1.0


@patch("app.services.compression_service.get_reranker")
def test_compress_chunks_respects_max_sentences_per_chunk(
    mock_get_reranker,
):
    mock_reranker = MagicMock()
    mock_reranker.predict.return_value = [3.0, 2.0, 1.0]
    mock_get_reranker.return_value = mock_reranker

    chunk = {
        "content": (
            "First sentence contains useful information. "
            "Second sentence contains useful information. "
            "Third sentence contains useful information."
        )
    }

    results = compress_chunks(
        query="Useful information",
        chunks=[chunk],
        max_sentences_per_chunk=1,
    )

    assert len(results) == 1
    assert results[0]["content"] == (
        "First sentence contains useful information."
    )


@patch("app.services.compression_service.get_reranker")
def test_compress_chunks_discards_irrelevant_sentences(
    mock_get_reranker,
):
    mock_reranker = MagicMock()
    mock_reranker.predict.return_value = [-5.0, -6.0]
    mock_get_reranker.return_value = mock_reranker

    chunk = {
        "content": (
            "This sentence discusses unrelated database operations. "
            "This sentence describes unrelated frontend styling."
        )
    }

    results = compress_chunks(
        query="FastAPI dependency injection",
        chunks=[chunk],
        min_relevance_score=-4.0,
    )

    assert results == []


def test_compress_chunks_returns_empty_list_for_empty_input():
    assert compress_chunks(query="FastAPI", chunks=[]) == []



@patch("app.services.compression_service.get_reranker")
def test_compress_chunks_removes_duplicate_sentences_across_chunks(
    mock_get_reranker,
):
    mock_reranker = MagicMock()
    mock_reranker.predict.side_effect = [
        [2.0, 1.0],
        [3.0, 2.0],
    ]
    mock_get_reranker.return_value = mock_reranker

    duplicate_sentence = (
        "FastAPI supports dependency injection for reusable components."
    )

    chunks = [
        {
            "chunk_id": "chunk-1",
            "content": (
                duplicate_sentence
                + " Pydantic validates incoming request data automatically."
            ),
        },
        {
            "chunk_id": "chunk-2",
            "content": (
                duplicate_sentence
                + " Middleware processes incoming requests before endpoints."
            ),
        },
    ]

    results = compress_chunks(
        query="FastAPI request processing",
        chunks=chunks,
    )

    assert len(results) == 2
    assert duplicate_sentence in results[0]["content"]
    assert duplicate_sentence not in results[1]["content"]
    assert results[0]["chunk_id"] == "chunk-1"
    assert results[1]["chunk_id"] == "chunk-2"
    assert results[1]["original_content"] == chunks[1]["content"]






def test_compress_chunks_rejects_empty_query():
    with pytest.raises(ValueError, match="Compression query cannot be empty"):
        compress_chunks(query=" ", chunks=[{"content": "Some useful content."}])


def test_compress_chunks_rejects_invalid_max_sentences():
    with pytest.raises(ValueError, match="max_sentences_per_chunk must be at least 1"):
        compress_chunks(
            query="FastAPI",
            chunks=[{"content": "Some useful content."}],
            max_sentences_per_chunk=0,
        )


def test_compress_chunks_preserves_wrapped_lines_and_deduplicates_when_threshold_is_none():
    chunks = [
        {
            "chunk_id": "chunk-1",
            "content": (
                "Memory in a Generative AI application\n"
                "helps maintain conversational continuity.\n"
                "• Short-term memory keeps thread state."
            ),
        },
        {
            "chunk_id": "chunk-2",
            "content": (
                "• Short-term memory keeps thread state.\n"
                "• Long-term memory persists facts across sessions."
            ),
        },
    ]

    results = compress_chunks(
        query="Explain memory concepts",
        chunks=chunks,
        max_sentences_per_chunk=50,
        min_relevance_score=None,
    )

    assert len(results) == 2
    assert "application helps maintain conversational continuity." in results[0]["content"]
    assert "• Short-term memory keeps thread state." in results[0]["content"]
    assert "• Short-term memory keeps thread state." not in results[1]["content"]
    assert "• Long-term memory persists facts across sessions." in results[1]["content"]
