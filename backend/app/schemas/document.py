
from uuid import UUID

from pydantic import BaseModel, HttpUrl, ConfigDict, Field

from datetime import datetime



class DocumentIngestRequest(BaseModel):
    organization_id: UUID
    source_url: HttpUrl


class DocumentIngestResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    source_url: str | None = None
    status: str
    chunk_count: int

    model_config = ConfigDict(from_attributes=True)


class TextDocumentIngestRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)


class MultiDocumentIngestRequest(BaseModel):
    organization_id: UUID
    source_urls: list[HttpUrl] = Field(
        min_length=1,
        max_length=20,
    )


class DocumentIngestFailure(BaseModel):
    source_url: str
    error: str


class MultiDocumentIngestResponse(BaseModel):
    total_urls: int
    successful: int
    failed: int
    documents: list[DocumentIngestResponse]
    failures: list[DocumentIngestFailure]


class DocumentListItem(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    source_url: str | None
    status: str
    chunk_count: int
    created_at: datetime


class DocumentListResponse(BaseModel):
    total_documents: int
    documents: list[DocumentListItem]


class FileIngestFailure(BaseModel):
    filename: str
    error: str


class FileIngestResponse(BaseModel):
    total_files: int
    successful: int
    failed: int
    documents: list[DocumentIngestResponse]
    failures: list[FileIngestFailure]
