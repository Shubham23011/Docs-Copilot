
import httpx

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.dependencies import get_current_user
from app.db.base import get_db
from app.db.models import Document, User

from app.schemas.document import (
    DocumentIngestRequest,
    DocumentIngestResponse,
    MultiDocumentIngestRequest,
    MultiDocumentIngestResponse,
    DocumentIngestFailure,
    DocumentListItem,
    DocumentListResponse,
    FileIngestFailure,
    FileIngestResponse,
    TextDocumentIngestRequest,
)

from app.services.file_loader import MAX_UPLOAD_BYTES
from app.services.ingestion_service import (
    ingest_pasted_text,
    ingest_single_document,
    ingest_uploaded_file,
)


router = APIRouter(prefix="/documents", tags=["Documents"])


def document_to_response(document, chunk_count: int) -> dict:
    """Convert an ORM document into the API response format."""

    return {
        "id": document.id,
        "organization_id": document.organization_id,
        "name": document.name,
        "source_url": document.source_url,
        "status": document.status,
        "chunk_count": chunk_count,
    }


def get_ingestion_error(exc: Exception) -> str:
    """Convert ingestion exceptions into readable error messages."""

    if isinstance(exc, httpx.HTTPStatusError):
        return f"Source website returned HTTP {exc.response.status_code}"

    if isinstance(exc, httpx.RequestError):
        return "Unable to connect to the source website."

    if isinstance(exc, ValueError):
        return str(exc)

    return "Unable to ingest document due to an internal error."


# --------------------------------------------------
# List Documents
# --------------------------------------------------

@router.get(
    "",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
)
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    documents = db.scalars(
        select(Document)
        .options(selectinload(Document.chunks))
        .where(
            Document.organization_id == current_user.organization_id
        )
        .order_by(Document.created_at.desc())
    ).all()

    document_items = [
        DocumentListItem(
            id=document.id,
            organization_id=document.organization_id,
            name=document.name,
            source_url=document.source_url,
            status=document.status,
            chunk_count=len(document.chunks),
            created_at=document.created_at,
        )
        for document in documents
    ]

    return {
        "total_documents": len(document_items),
        "documents": document_items,
    }


# --------------------------------------------------
# Get Document
# --------------------------------------------------

@router.get(
    "/{document_id}",
    response_model=DocumentListItem,
    status_code=status.HTTP_200_OK,
)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = db.scalar(
        select(Document)
        .options(selectinload(Document.chunks))
        .where(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return DocumentListItem(
        id=document.id,
        organization_id=document.organization_id,
        name=document.name,
        source_url=document.source_url,
        status=document.status,
        chunk_count=len(document.chunks),
        created_at=document.created_at,
    )


# --------------------------------------------------
# Delete Document
# --------------------------------------------------

@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    try:
        db.delete(document)
        db.commit()

    except Exception:
        db.rollback()
        raise


MAX_UPLOAD_FILES = 10


# --------------------------------------------------
# File Ingestion
# --------------------------------------------------

@router.post(
    "/ingest/files",
    response_model=FileIngestResponse,
    status_code=status.HTTP_200_OK,
)
async def ingest_files(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select at least one file to upload.",
        )

    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="You can upload a maximum of 10 files at once.",
        )

    successful_documents = []
    failures = []

    for upload in files:
        filename = upload.filename or "upload"

        try:
            data = await upload.read(MAX_UPLOAD_BYTES + 1)
            document = await ingest_uploaded_file(
                filename=upload.filename,
                data=data,
                organization_id=current_user.organization_id,
                db=db,
            )

            successful_documents.append(
                document_to_response(
                    document,
                    len(document.chunks),
                )
            )

        except Exception as exc:
            db.rollback()

            failures.append(
                FileIngestFailure(
                    filename=filename,
                    error=get_ingestion_error(exc),
                )
            )

        finally:
            await upload.close()

    return {
        "total_files": len(files),
        "successful": len(successful_documents),
        "failed": len(failures),
        "documents": successful_documents,
        "failures": failures,
    }


# --------------------------------------------------
# Paste Text Ingestion
# --------------------------------------------------

@router.post(
    "/ingest/text",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_text_document(
    request: TextDocumentIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        document = await ingest_pasted_text(
            title=request.title,
            content=request.content,
            organization_id=current_user.organization_id,
            db=db,
        )

        return document_to_response(
            document,
            len(document.chunks),
        )

    except Exception as exc:
        db.rollback()

        error_message = get_ingestion_error(exc)

        status_code = (
            status.HTTP_422_UNPROCESSABLE_ENTITY
            if isinstance(exc, ValueError)
            else status.HTTP_500_INTERNAL_SERVER_ERROR
        )

        raise HTTPException(
            status_code=status_code,
            detail=error_message,
        )


# --------------------------------------------------
# Single Document Ingestion
# --------------------------------------------------

@router.post(
    "/ingest",
    response_model=DocumentIngestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_document(
    request: DocumentIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        document = await ingest_single_document(
            source_url=str(request.source_url),
            organization_id=current_user.organization_id,
            db=db,
        )

        return document_to_response(
            document,
            len(document.chunks),
        )

    except Exception as exc:
        db.rollback()

        error_message = get_ingestion_error(exc)

        status_code = (
            status.HTTP_502_BAD_GATEWAY
            if isinstance(exc, (httpx.HTTPStatusError, httpx.RequestError))
            else status.HTTP_422_UNPROCESSABLE_ENTITY
            if isinstance(exc, ValueError)
            else status.HTTP_500_INTERNAL_SERVER_ERROR
        )

        raise HTTPException(
            status_code=status_code,
            detail=error_message,
        )


# --------------------------------------------------
# Bulk Document Ingestion
# --------------------------------------------------

@router.post(
    "/ingest/bulk",
    response_model=MultiDocumentIngestResponse,
    status_code=status.HTTP_200_OK,
)
async def ingest_documents_bulk(
    request: MultiDocumentIngestRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    successful_documents = []
    failures = []

    for source_url in request.source_urls:
        try:
            document = await ingest_single_document(
                source_url=str(source_url),
                organization_id=current_user.organization_id,
                db=db,
            )

            successful_documents.append(
                document_to_response(
                    document,
                    len(document.chunks),
                )
            )

        except Exception as exc:
            db.rollback()

            failures.append(
                DocumentIngestFailure(
                    source_url=str(source_url),
                    error=get_ingestion_error(exc),
                )
            )

    return {
        "total_urls": len(request.source_urls),
        "successful": len(successful_documents),
        "failed": len(failures),
        "documents": successful_documents,
        "failures": failures,
    }
