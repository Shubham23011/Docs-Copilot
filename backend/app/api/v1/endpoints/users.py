
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.db.models import Invitation, User
from app.schemas.user import UserCreateRequest, UserResponse
from app.core.security import hash_password
from app.services.invitation_service import (
    hash_invitation_token,
    is_invitation_valid,
)


router = APIRouter(prefix="/users", tags=["Users"])


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    request: UserCreateRequest,
    db: Session = Depends(get_db),
):
    # 1. Hash the supplied invitation token.
    token_hash = hash_invitation_token(
        request.invitation_token
    )

    # 2. Retrieve and lock the invitation.
    invitation = db.scalar(
        select(Invitation)
        .where(Invitation.token_hash == token_hash)
        .with_for_update()
    )

    if invitation is None or not is_invitation_valid(invitation):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invitation.",
        )

    # 3. Check whether this email is already registered.
    existing_user = db.scalar(
        select(User).where(
            User.email == invitation.email,
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already registered.",
        )

    # 4. Create the invited user.
    user = User(
        organization_id=invitation.organization_id,
        email=invitation.email,
        password_hash=hash_password(request.password),
        role="member",
    )

    # 5. Mark the invitation as accepted.
    invitation.accepted_at = datetime.now(timezone.utc)

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == "uq_user_email":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already registered.",
            ) from exc

        raise

    except Exception:
        db.rollback()
        raise

    return user
