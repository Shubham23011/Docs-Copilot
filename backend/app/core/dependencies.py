
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.db.models import User
from app.services.auth_service import verify_access_token


bearer_scheme = HTTPBearer(
    auto_error=False,
)



def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:

    # Handle missing Bearer credentials
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = verify_access_token(credentials.credentials)

    if payload is None:
        raise credentials_exception

    user_id = payload.get("sub")
    organization_id = payload.get("organization_id")

    if not user_id or not organization_id:
        raise credentials_exception

    try:
        user_uuid = UUID(user_id)
        organization_uuid = UUID(organization_id)
    except (ValueError, TypeError):
        raise credentials_exception

    user = db.scalar(
        select(User).where(
            User.id == user_uuid,
            User.organization_id == organization_uuid,
        )
    )

    if user is None:
        raise credentials_exception

    return user


def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )

    return current_user
