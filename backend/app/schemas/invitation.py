from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, ConfigDict


class InvitationCreateRequest(BaseModel):
    email: EmailStr


class InvitationCreateResponse(BaseModel):
    id: UUID
    email: EmailStr
    expires_at: datetime
    invitation_token: str


class InvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    email: EmailStr
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
