from uuid import UUID
from datetime import datetime
from typing import Annotated
from pydantic import StringConstraints
from pydantic import BaseModel, ConfigDict, Field


class ConversationCreateRequest(BaseModel):
    title: Annotated[
        str,
        StringConstraints(max_length=255, strip_whitespace=True),
    ] | None = None


class ConversationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID
    title: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConversationListResponse(BaseModel):
    total_conversations: int
    conversations: list[ConversationResponse]
