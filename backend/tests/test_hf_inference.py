import math
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.core.config import Settings
from app.services.embedding_service import generate_embeddings
from app.services.hf_inference import post_hf_inference
from app.services.reranking_service import rerank_chunks


def test_settings_use_remote_hf_inference_flag():
    local_default = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://u:p@localhost:5432/db",
        GROQ_API_KEY="gsk-test",
        JWT_SECRET_KEY="x" * 32,
    )
    assert local_default.use_remote_hf_inference is False

    token_set = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://u:p@localhost:5432/db",
        GROQ_API_KEY="gsk-test",
        JWT_SECRET_KEY="x" * 32,
        HF_API_TOKEN="hf_test_token",
    )
    assert token_set.use_remote_hf_inference is True

    explicit_local = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://u:p@localhost:5432/db",
        GROQ_API_KEY="gsk-test",
        JWT_SECRET_KEY="x" * 32,
        HF_API_TOKEN="hf_test_token",
        USE_LOCAL_MODELS=True,
    )
    assert explicit_local.use_remote_hf_inference is False


def test_post_hf_inference_retries_on_503_warmup():
    warmup_response = SimpleNamespace(
        status_code=503,
        json=lambda: {"estimated_time": 1.0},
        raise_for_status=MagicMock(),
    )
    ok_response = SimpleNamespace(
        status_code=200,
        json=lambda: [[0.1] * 384],
        raise_for_status=MagicMock(),
    )

    with (
        patch("app.services.hf_inference.settings") as mock_settings,
        patch(
            "app.services.hf_inference.httpx.post",
            side_effect=[warmup_response, ok_response],
        ) as mock_post,
        patch("app.services.hf_inference.time.sleep") as mock_sleep,
    ):
        mock_settings.HF_API_TOKEN = "hf_test"
        result = post_hf_inference(
            "sentence-transformers/all-MiniLM-L6-v2",
            {"inputs": ["hello"]},
            task="feature-extraction",
        )

    assert len(result) == 1
    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(1.0)
    assert (
        mock_post.call_args.args[0]
        == "https://router.huggingface.co/hf-inference/models/sentence-transformers/all-MiniLM-L6-v2/pipeline/feature-extraction"
    )


def test_generate_embeddings_uses_remote_hf_batches_and_normalizes():
    texts = [f"chunk {i}" for i in range(35)]
    raw_batch_1 = [[3.0, 4.0] + [0.0] * 382 for _ in range(32)]
    raw_batch_2 = [[[1.0] * 384, [1.0] * 384] for _ in range(3)]

    with (
        patch("app.services.embedding_service.settings") as mock_settings,
        patch(
            "app.services.embedding_service.post_hf_inference",
            side_effect=[raw_batch_1, raw_batch_2],
        ) as mock_hf,
        patch("app.services.embedding_service.get_embedding_model") as mock_local,
    ):
        mock_settings.use_remote_hf_inference = True
        mock_settings.HF_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

        embeddings = generate_embeddings(texts)

    assert len(embeddings) == 35
    assert mock_hf.call_count == 2
    mock_local.assert_not_called()
    assert math.isclose(embeddings[0][0], 0.6, rel_tol=1e-6)
    assert math.isclose(embeddings[0][1], 0.8, rel_tol=1e-6)
    norm_last = math.sqrt(sum(v * v for v in embeddings[-1]))
    assert math.isclose(norm_last, 1.0, rel_tol=1e-6)


def test_rerank_chunks_uses_remote_hf_and_falls_back_cleanly():
    chunks = [
        {"chunk_id": "1", "content": "unrelated", "similarity_score": 0.4},
        {"chunk_id": "2", "content": "exact answer", "similarity_score": 0.6},
    ]

    with (
        patch("app.services.reranking_service.settings") as mock_settings,
        patch(
            "app.services.reranking_service.post_hf_inference",
            return_value=[
                {"label": "LABEL_0", "score": 0.1},
                {"label": "LABEL_0", "score": 0.9},
            ],
        ),
        patch("app.services.reranking_service.get_reranker") as mock_local,
    ):
        mock_settings.use_remote_hf_inference = True
        mock_settings.HF_RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

        reranked = rerank_chunks("find answer", chunks, top_k=2)

    assert [c["chunk_id"] for c in reranked] == ["2", "1"]
    assert reranked[0]["rerank_score"] > 2.0
    assert reranked[1]["rerank_score"] < -2.0
    mock_local.assert_not_called()

    with (
        patch("app.services.reranking_service.settings") as mock_settings,
        patch(
            "app.services.reranking_service.post_hf_inference",
            side_effect=RuntimeError("HF timeout"),
        ),
    ):
        mock_settings.use_remote_hf_inference = True
        mock_settings.HF_RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

        fallback = rerank_chunks("find answer", chunks, top_k=2)

    assert [c["chunk_id"] for c in fallback] == ["1", "2"]
    assert fallback[0]["rerank_score"] is None
