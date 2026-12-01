
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.services.ingestion_service import (
    ingest_pasted_text,
    ingest_single_document,
    ingest_uploaded_file,
)


@pytest.mark.anyio
async def test_ingest_single_document_success():
    organization_id = uuid4()
    document_id = uuid4()

    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
        ) as mock_chunk,
        patch(
            "app.services.ingestion_service.generate_embeddings",
        ) as mock_embeddings,
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="FastAPI documentation content.",
        )

        mock_chunk.return_value = [
            "First documentation chunk.",
            "Second documentation chunk.",
        ]

        mock_embeddings.return_value = [
            [0.1] * 384,
            [0.2] * 384,
        ]

        mock_db = MagicMock()
        mock_db.scalar.return_value = None

        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            document_id,
        )

        result = await ingest_single_document(
            source_url="https://example.com/docs",
            organization_id=organization_id,
            db=mock_db,
        )

        assert result.id == document_id
        assert result.name == "FastAPI Documentation"
        assert result.source_url == "https://example.com/docs"
        assert result.organization_id == organization_id
        assert result.status == "embedded"

        mock_load.assert_awaited_once_with(
            "https://example.com/docs"
        )

        mock_chunk.assert_called_once_with(
            "FastAPI documentation content.",
            chunk_size=1000,
            chunk_overlap=150,
        )

        mock_embeddings.assert_called_once_with(
            mock_chunk.return_value
        )

        mock_db.add.assert_called_once()
        mock_db.add_all.assert_called_once()
        mock_db.commit.assert_called_once()
        mock_db.refresh.assert_called_once_with(result)

        saved_chunks = mock_db.add_all.call_args.args[0]

        assert len(saved_chunks) == 2
        assert saved_chunks[0].content == "First documentation chunk."
        assert saved_chunks[1].content == "Second documentation chunk."
        assert saved_chunks[0].chunk_index == 0
        assert saved_chunks[1].chunk_index == 1

        for index, chunk in enumerate(saved_chunks):
            assert chunk.organization_id == organization_id
            assert chunk.document_id == document_id
            assert chunk.embedding == mock_embeddings.return_value[index]


@pytest.mark.anyio
async def test_ingest_single_document_rejects_duplicate_url():
    organization_id = uuid4()

    existing_document = SimpleNamespace(
        id=uuid4(),
        source_url="https://example.com/docs",
        organization_id=organization_id,
    )

    mock_db = MagicMock()
    mock_db.scalar.return_value = existing_document

    with patch(
        "app.services.ingestion_service.load_document",
        new_callable=AsyncMock,
    ) as mock_load:
        with pytest.raises(
            ValueError,
            match="This URL has already been ingested",
        ):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=organization_id,
                db=mock_db,
            )

    mock_load.assert_not_awaited()
    mock_db.add.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_ingest_single_document_rejects_empty_chunks():
    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=[],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
        ) as mock_embeddings,
    ):
        mock_load.return_value = SimpleNamespace(
            title="Empty Documentation",
            source_url="https://example.com/empty",
            content="",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None

        with pytest.raises(
            ValueError,
            match="No text chunks were generated",
        ):
            await ingest_single_document(
                source_url="https://example.com/empty",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_embeddings.assert_not_called()
        mock_db.add.assert_not_called()
        mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_ingest_single_document_handles_loading_failure():
    with patch(
        "app.services.ingestion_service.load_document",
        new_callable=AsyncMock,
        side_effect=RuntimeError("Unable to load webpage"),
    ):
        mock_db = MagicMock()
        mock_db.scalar.return_value = None

        with pytest.raises(
            RuntimeError,
            match="Unable to load webpage",
        ):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_db.add.assert_not_called()
        mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_ingest_single_document_handles_embedding_failure():
    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Documentation chunk."],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
            side_effect=RuntimeError("Embedding generation failed"),
        ),
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="Documentation content.",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None

        with pytest.raises(
            RuntimeError,
            match="Embedding generation failed",
        ):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_db.add.assert_not_called()
        mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_ingest_single_document_rolls_back_on_embedding_count_mismatch():
    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=[
                "First documentation chunk.",
                "Second documentation chunk.",
            ],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.1] * 384],
        ),
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="Documentation content.",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            uuid4(),
        )

        with pytest.raises(ValueError, match="shorter than argument"):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()
        mock_db.add_all.assert_not_called()


@pytest.mark.anyio
async def test_ingest_single_document_handles_duplicate_integrity_error():
    organization_id = uuid4()

    original_error = SimpleNamespace(
        diag=SimpleNamespace(
            constraint_name="uq_document_org_source_url"
        )
    )

    integrity_error = IntegrityError(
        "INSERT",
        {},
        original_error,
    )

    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Documentation chunk."],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.1] * 384],
        ),
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="Documentation content.",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            uuid4(),
        )
        mock_db.commit.side_effect = integrity_error

        with pytest.raises(
            ValueError,
            match="This URL has already been ingested",
        ):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=organization_id,
                db=mock_db,
            )

        mock_db.rollback.assert_called_once()


@pytest.mark.anyio
async def test_ingest_single_document_reraises_other_integrity_errors():
    original_error = SimpleNamespace(
        diag=SimpleNamespace(
            constraint_name="some_other_constraint"
        )
    )

    integrity_error = IntegrityError(
        "INSERT",
        {},
        original_error,
    )

    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Documentation chunk."],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.1] * 384],
        ),
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="Documentation content.",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            uuid4(),
        )
        mock_db.commit.side_effect = integrity_error

        with pytest.raises(IntegrityError):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_db.rollback.assert_called_once()


@pytest.mark.anyio
async def test_ingest_single_document_rolls_back_on_unexpected_database_error():
    with (
        patch(
            "app.services.ingestion_service.load_document",
            new_callable=AsyncMock,
        ) as mock_load,
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Documentation chunk."],
        ),
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.1] * 384],
        ),
    ):
        mock_load.return_value = SimpleNamespace(
            title="FastAPI Documentation",
            source_url="https://example.com/docs",
            content="Documentation content.",
        )

        mock_db = MagicMock()
        mock_db.scalar.return_value = None
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            uuid4(),
        )
        mock_db.commit.side_effect = RuntimeError(
            "Database connection failed"
        )

        with pytest.raises(
            RuntimeError,
            match="Database connection failed",
        ):
            await ingest_single_document(
                source_url="https://example.com/docs",
                organization_id=uuid4(),
                db=mock_db,
            )

        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_called_once()


@pytest.mark.anyio
async def test_ingest_uploaded_file_txt_success():
    organization_id = uuid4()
    document_id = uuid4()

    with (
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Uploaded txt chunk."],
        ) as mock_chunk,
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.3] * 384],
        ) as mock_embeddings,
    ):
        mock_db = MagicMock()
        mock_db.scalar.return_value = None
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            document_id,
        )

        result = await ingest_uploaded_file(
            filename="../docs/notes.txt",
            data=b"Uploaded txt documentation content.",
            organization_id=organization_id,
            db=mock_db,
        )

        assert result.id == document_id
        assert result.name == "notes.txt"
        assert result.source_url == "file://notes.txt"
        assert result.organization_id == organization_id
        assert result.status == "embedded"

        mock_chunk.assert_called_once_with(
            "Uploaded txt documentation content.",
            chunk_size=1000,
            chunk_overlap=150,
        )
        mock_embeddings.assert_called_once_with(["Uploaded txt chunk."])
        mock_db.add_all.assert_called_once()
        mock_db.commit.assert_called_once()


@pytest.mark.anyio
async def test_ingest_uploaded_file_rejects_duplicate_filename():
    organization_id = uuid4()
    existing_document = SimpleNamespace(
        id=uuid4(),
        source_url="file://guide.pdf",
        organization_id=organization_id,
    )

    mock_db = MagicMock()
    mock_db.scalar.return_value = existing_document

    with pytest.raises(
        ValueError,
        match="This file has already been ingested",
    ):
        await ingest_uploaded_file(
            filename="guide.pdf",
            data=b"%PDF-1.4\n...",
            organization_id=organization_id,
            db=mock_db,
        )

    mock_db.add.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_ingest_pasted_text_success():
    organization_id = uuid4()
    document_id = uuid4()

    with (
        patch(
            "app.services.ingestion_service.chunk_text",
            return_value=["Pasted note chunk."],
        ) as mock_chunk,
        patch(
            "app.services.ingestion_service.generate_embeddings",
            return_value=[[0.4] * 384],
        ) as mock_embeddings,
    ):
        mock_db = MagicMock()
        mock_db.flush.side_effect = lambda: setattr(
            mock_db.add.call_args.args[0],
            "id",
            document_id,
        )

        result = await ingest_pasted_text(
            title="  Team   Sync  Notes  ",
            content="Line 1\r\nLine 2  ",
            organization_id=organization_id,
            db=mock_db,
        )

        assert result.id == document_id
        assert result.name == "Team Sync Notes"
        assert result.source_url is None
        assert result.status == "embedded"

        mock_db.scalar.assert_not_called()
        mock_chunk.assert_called_once_with(
            "Line 1\nLine 2",
            chunk_size=1000,
            chunk_overlap=150,
        )
        mock_embeddings.assert_called_once_with(["Pasted note chunk."])
        mock_db.commit.assert_called_once()


@pytest.mark.anyio
async def test_ingest_pasted_text_rejects_blank_title_or_content():
    mock_db = MagicMock()

    with pytest.raises(ValueError, match="title is required"):
        await ingest_pasted_text(
            title="   ",
            content="Valid content",
            organization_id=uuid4(),
            db=mock_db,
        )

    with pytest.raises(ValueError, match="cannot be empty"):
        await ingest_pasted_text(
            title="Valid Title",
            content="  \r\n ",
            organization_id=uuid4(),
            db=mock_db,
        )

    mock_db.add.assert_not_called()
