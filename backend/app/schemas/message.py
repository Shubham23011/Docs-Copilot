from uuid import UUID
from datetime import datetime
from typing import Literal
from typing import Annotated
from pydantic import StringConstraints
from pydantic import BaseModel, ConfigDict, StringConstraints


class MessageCreateRequest(BaseModel):
    content: Annotated[
        str,
        StringConstraints(min_length=1, max_length=10000, strip_whitespace=True),
    ]


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageSource(BaseModel):
    document_id: UUID
    document_name: str
    chunk_id: UUID
    chunk_index: int
    similarity_score: float | None = None
    rerank_score: float | None = None


class ChatResponse(BaseModel):
    conversation_id: UUID
    user_message: MessageResponse
    assistant_message: MessageResponse
    sources: list[MessageSource]
