
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.base import get_db
from app.db.models import Conversation, User
from app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationListResponse,
)


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


# --------------------------------------------------
# List Conversations
# --------------------------------------------------

@router.get(
    "",
    response_model=ConversationListResponse,
)
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversations = db.scalars(
        select(Conversation)
        .where(
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.created_at.desc())
    ).all()

    return {
        "total_conversations": len(conversations),
        "conversations": conversations,
    }


# --------------------------------------------------
# Delete Conversation
# --------------------------------------------------

@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
        )
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    try:
        db.delete(conversation)
        db.commit()
    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# Create Conversation
# --------------------------------------------------

@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    request: ConversationCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conversation = Conversation(
        organization_id=current_user.organization_id,
        user_id=current_user.id,
        title=request.title,
    )

    try:
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    except Exception:
        db.rollback()
        raise

    return conversation
