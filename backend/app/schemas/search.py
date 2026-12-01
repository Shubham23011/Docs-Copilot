
from pydantic import BaseModel, Field
from uuid import UUID
from typing import Annotated
from pydantic import StringConstraints


class SearchRequest(BaseModel):
    query: Annotated[
        str,
        StringConstraints(min_length=1, max_length=2000, strip_whitespace=True),
    ]
    top_k: int = Field(default=5, ge=1, le=20)


class SearchResult(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_name: str
    chunk_index: int
    content: str
    similarity_score: float | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total_results: int
