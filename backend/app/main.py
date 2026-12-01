
from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.base import get_db

from app.core.dependencies import get_current_user
from app.db.models import User

from app.api.v1.endpoints.documents import router as documents_router
from app.api.v1.endpoints.search import router as search_router
from app.api.v1.endpoints.conversations import router as conversations_router
from app.api.v1.endpoints.users import router as users_router
from app.api.v1.endpoints.messages import router as messages_router
from app.api.v1.endpoints import auth
from app.api.v1.endpoints.invitations import router as invitations_router


app = FastAPI(
    title=settings.APP_NAME,
    description="Multi-tenant documentation knowledge discovery platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router, prefix="/api/v1")
app.include_router(search_router, prefix="/api/v1")
app.include_router(conversations_router, prefix="/api/v1",)
app.include_router(users_router, prefix="/api/v1")
app.include_router(messages_router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(invitations_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "message": "Welcome to Docs Copilot API",
        "status": "running",
    }


@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected",
        }

@app.get("/api/v1/auth/me")
def read_current_user(
    current_user: User = Depends(get_current_user),
):
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "organization_id": str(current_user.organization_id),
        "role": current_user.role,
    }
