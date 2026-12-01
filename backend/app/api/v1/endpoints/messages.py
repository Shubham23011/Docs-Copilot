
import json
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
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
from app.services.answer_service import (
    NO_RELEVANT_DOCS_ANSWER,
    generate_rag_answer,
    prepare_rag_context,
)
from app.services.llm_service import stream_response


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/conversations", tags=["Messages"])


def _get_owned_conversation(
    db: Session,
    conversation_id: UUID,
    current_user: User,
) -> Conversation:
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

    return conversation


def _save_user_message_and_load_history(
    db: Session,
    conversation_id: UUID,
    content: str,
) -> tuple[Message, list[dict]]:
    user_message = Message(
        conversation_id=conversation_id,
        role="user",
        content=content,
    )

    db.add(user_message)
    db.commit()
    db.refresh(user_message)

    chat_history = db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.id != user_message.id,
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()

    history = [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in chat_history
    ]

    return user_message, history


def _save_assistant_message(
    db: Session,
    conversation_id: UUID,
    content: str,
) -> Message:
    assistant_message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=content,
    )

    try:
        db.add(assistant_message)
        db.commit()
        db.refresh(assistant_message)
    except Exception:
        db.rollback()
        raise

    return assistant_message


def _serialize_message(message: Message) -> dict:
    return MessageResponse.model_validate(message).model_dump(mode="json")


def _sse_event(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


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
    _get_owned_conversation(db, conversation_id, current_user)
    user_message, history = _save_user_message_and_load_history(
        db,
        conversation_id,
        request.content,
    )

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

    assistant_message = _save_assistant_message(
        db,
        conversation_id,
        rag_result["answer"],
    )

    return {
        "conversation_id": conversation_id,
        "user_message": user_message,
        "assistant_message": assistant_message,
        "sources": rag_result["sources"],
    }


# --------------------------------------------------
# Send Message (Streaming SSE)
# --------------------------------------------------

@router.post("/{conversation_id}/messages/stream")
def send_message_stream(
    conversation_id: UUID,
    request: MessageCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_conversation(db, conversation_id, current_user)
    user_message, history = _save_user_message_and_load_history(
        db,
        conversation_id,
        request.content,
    )

    def event_stream():
        try:
            yield _sse_event(
                "user_message",
                {"user_message": _serialize_message(user_message)},
            )

            prompt, sources = prepare_rag_context(
                query=request.content,
                organization_id=current_user.organization_id,
                db=db,
                chat_history=history,
            )

            yield _sse_event("sources", {"sources": sources})

            if prompt is None:
                full_answer = NO_RELEVANT_DOCS_ANSWER
                yield _sse_event("token", {"token": full_answer})
            else:
                answer_parts: list[str] = []
                for token in stream_response(prompt):
                    answer_parts.append(token)
                    yield _sse_event("token", {"token": token})

                full_answer = "".join(answer_parts).strip()
                if not full_answer:
                    raise RuntimeError("LLM returned an empty or invalid response.")

            assistant_message = _save_assistant_message(
                db,
                conversation_id,
                full_answer,
            )

            yield _sse_event(
                "done",
                {
                    "conversation_id": str(conversation_id),
                    "assistant_message": _serialize_message(assistant_message),
                    "sources": sources,
                },
            )

        except Exception:
            logger.exception("Error while streaming RAG response.")
            db.rollback()
            yield _sse_event(
                "error",
                {"detail": "Unable to generate an answer at this time."},
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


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
