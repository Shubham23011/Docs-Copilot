from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin
from app.db.base import get_db
from app.db.models import Invitation, User
from app.schemas.invitation import (
    InvitationCreateRequest,
    InvitationCreateResponse,
    InvitationResponse,
)
from app.services.invitation_service import (
    generate_invitation_token,
    hash_invitation_token,
    get_invitation_expiry,
)


router = APIRouter(
    prefix="/invitations",
    tags=["Invitations"],
)


@router.get(
    "",
    response_model=list[InvitationResponse],
    status_code=status.HTTP_200_OK,
)
def list_invitations(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    return db.scalars(
        select(Invitation)
        .where(Invitation.organization_id == current_admin.organization_id)
        .order_by(Invitation.created_at.desc())
    ).all()


@router.post(
    "",
    response_model=InvitationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(
    request: InvitationCreateRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_admin),
):
    email = str(request.email).strip().lower()

    # 1. Check whether the user already exists.
    existing_user = db.scalar(
        select(User).where(
            User.email == email,
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is already registered.",
        )

    # 2. Prevent duplicate active invitations.
    existing_invitation = db.scalar(
        select(Invitation).where(
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > func.now(),
        )
    )

    if existing_invitation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active invitation already exists for this email.",
        )

    # 3. Generate the raw token and its hash.
    token = generate_invitation_token()
    token_hash = hash_invitation_token(token)

    # 4. Create the invitation.
    invitation = Invitation(
        organization_id=current_admin.organization_id,
        email=email,
        token_hash=token_hash,
        expires_at=get_invitation_expiry(),
    )

    try:
        db.add(invitation)
        db.commit()
        db.refresh(invitation)

    except Exception:
        db.rollback()
        raise

    # 5. Return the raw token only once.
    return {
        "id": invitation.id,
        "email": invitation.email,
        "expires_at": invitation.expires_at,
        "invitation_token": token,
    }
