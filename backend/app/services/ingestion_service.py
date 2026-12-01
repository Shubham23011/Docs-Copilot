
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi.concurrency import run_in_threadpool

from app.db.models import Document, DocumentChunk
from app.services.document_loader import load_document
from app.services.embedding_service import generate_embeddings
from app.services.file_loader import (
    extract_upload_text,
    finalize_extracted_text,
    sanitize_upload_filename,
    upload_source_url,
)
from app.services.text_chunker import chunk_text

from sqlalchemy.exc import IntegrityError


URL_DUPLICATE_MESSAGE = (
    "This URL has already been ingested for this organization."
)
FILE_DUPLICATE_MESSAGE = (
    "This file has already been ingested for this organization."
)


def _existing_source(
    db: Session,
    organization_id: UUID,
    source_url: str,
) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.organization_id == organization_id,
            Document.source_url == source_url,
        )
    )


async def store_extracted_document(
    *,
    title: str,
    content: str,
    source_url: str | None,
    organization_id: UUID,
    db: Session,
    duplicate_message: str,
) -> Document:
    """Chunk, embed, and save extracted document text."""

    if source_url is not None:
        existing_document = _existing_source(
            db,
            organization_id,
            source_url,
        )

        if existing_document:
            raise ValueError(duplicate_message)

    chunks = chunk_text(
        content,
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
        name=title,
        source_url=source_url,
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
            raise ValueError(duplicate_message) from exc

        raise

    except Exception:
        db.rollback()
        raise

    return document


async def ingest_single_document(
    source_url: str,
    organization_id: UUID,
    db: Session,
) -> Document:
    """
    Load a webpage, generate chunks and embeddings,
    and save the document and chunks in PostgreSQL.
    """

    if _existing_source(db, organization_id, source_url):
        raise ValueError(URL_DUPLICATE_MESSAGE)

    loaded_document = await load_document(source_url)

    return await store_extracted_document(
        title=loaded_document.title,
        content=loaded_document.content,
        source_url=loaded_document.source_url,
        organization_id=organization_id,
        db=db,
        duplicate_message=URL_DUPLICATE_MESSAGE,
    )


async def ingest_uploaded_file(
    filename: str | None,
    data: bytes,
    organization_id: UUID,
    db: Session,
) -> Document:
    """Extract a PDF or TXT upload and store it for the organization."""

    safe_name = sanitize_upload_filename(filename)
    source_url = upload_source_url(safe_name)

    if _existing_source(db, organization_id, source_url):
        raise ValueError(FILE_DUPLICATE_MESSAGE)

    content = await run_in_threadpool(
        extract_upload_text,
        safe_name,
        data,
    )

    return await store_extracted_document(
        title=safe_name,
        content=content,
        source_url=source_url,
        organization_id=organization_id,
        db=db,
        duplicate_message=FILE_DUPLICATE_MESSAGE,
    )


async def ingest_pasted_text(
    *,
    title: str,
    content: str,
    organization_id: UUID,
    db: Session,
) -> Document:
    """Validate pasted text content and store it for the organization."""

    clean_title = " ".join(title.split())
    if not clean_title:
        raise ValueError("A document title is required.")
    if len(clean_title) > 200:
        raise ValueError("Document title must be 200 characters or fewer.")

    normalized_content = finalize_extracted_text(
        content,
        empty_message="Pasted text cannot be empty.",
    )

    return await store_extracted_document(
        title=clean_title,
        content=normalized_content,
        source_url=None,
        organization_id=organization_id,
        db=db,
        duplicate_message="This document has already been ingested for this organization.",
    )
