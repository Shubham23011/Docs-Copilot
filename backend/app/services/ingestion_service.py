
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi.concurrency import run_in_threadpool

from app.db.models import Document, DocumentChunk
from app.services.document_loader import load_document
from app.services.text_chunker import chunk_text
from app.services.embedding_service import generate_embeddings

from sqlalchemy.exc import IntegrityError


async def ingest_single_document(
    source_url: str,
    organization_id: UUID,
    db: Session,
) -> Document:
    """
    Load a webpage, generate chunks and embeddings,
    and save the document and chunks in PostgreSQL.
    """

    # 1. Check whether this URL already exists for the organization.
    existing_document = db.scalar(
        select(Document).where(
            Document.organization_id == organization_id,
            Document.source_url == source_url,
        )
    )

    if existing_document:
        raise ValueError(
            "This URL has already been ingested for this organization."
        )

    # 2. Load and extract webpage content.
    loaded_document = await load_document(source_url)

    # 3. Split content into chunks.
    chunks = chunk_text(
        loaded_document.content,
        chunk_size=1000,
        chunk_overlap=150,
    )

    if not chunks:
        raise ValueError("No text chunks were generated.")

    # 4. Generate embeddings.
    embeddings = await run_in_threadpool(
        generate_embeddings,
        chunks,
    )

    # 5. Create document record.
    document = Document(
        organization_id=organization_id,
        name=loaded_document.title,
        source_url=loaded_document.source_url,
        status="embedded",
    )

    try:
        db.add(document)
        db.flush()

        # Create chunk records.
        chunk_records = [
            DocumentChunk(
                organization_id=organization_id,
                document_id=document.id,
                content=chunk,
                chunk_index=index,
                embedding=embedding,
            )
            for index, (chunk, embedding) in enumerate(
                zip(chunks, embeddings, strict=True)
            )
        ]

        db.add_all(chunk_records)
        db.commit()
        db.refresh(document)

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == "uq_document_org_source_url":
            raise ValueError(
                "This URL has already been ingested for this organization."
            ) from exc

        raise

    except Exception:
        db.rollback()
        raise

    return document
