
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.base import get_db
from app.db.models import User
from app.schemas.search import SearchRequest, SearchResponse
from app.services.retrieval_service import search_similar_chunks


router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
)
def semantic_search(
    request: SearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        results = search_similar_chunks(
            query=request.query,
            organization_id=current_user.organization_id,
            db=db,
            top_k=request.top_k,
        )

        return {
            "query": request.query,
            "results": results,
            "total_results": len(results),
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
