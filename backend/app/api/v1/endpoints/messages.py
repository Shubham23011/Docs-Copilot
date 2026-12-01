
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.base import get_db
from app.db.models import Conversation, Message, User
from app.schemas.message import (
    MessageCreateRequest,
    ChatResponse,
    MessageResponse,
)
from app.services.answer_service import generate_rag_answer


router = APIRouter(prefix="/conversations", tags=["Messages"])


# --------------------------------------------------
# Send Message
# --------------------------------------------------

@router.post(
    "/{conversation_id}/messages",
    response_model=ChatResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    conversation_id: UUID,
    request: MessageCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Validate conversation ownership.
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

    # 2. Save the user's message.
    user_message = Message(
        conversation_id=conversation_id,
        role="user",
        content=request.content,
    )

    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    # 3. Retrieve previous conversation messages.
    chat_history = db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.id != user_message.id,
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    # 4. Convert messages into the expected format.
    history = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in chat_history
    ]

    # 5. Generate the RAG answer.
    try:
        rag_result = generate_rag_answer(
            query=request.content,
            organization_id=current_user.organization_id,
            db=db,
            chat_history=history,
        )

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate an answer at this time.",
        ) from exc

    # 6. Save the assistant's response.
    assistant_message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=rag_result["answer"],
    )

    try:
        db.add(assistant_message)
        db.commit()
        db.refresh(assistant_message)

    except Exception:
        db.rollback()
        raise

    # 7. Return messages and sources.
    return {
        "conversation_id": conversation_id,
        "user_message": user_message,
        "assistant_message": assistant_message,
        "sources": rag_result["sources"],
    }


# --------------------------------------------------
# Get Conversation Messages
# --------------------------------------------------

@router.get(
    "/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
def get_conversation_messages(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Verify conversation ownership.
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

    # 2. Retrieve messages chronologically.
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    return messages
