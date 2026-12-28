from fastapi import APIRouter, HTTPException, Query
from schemas.search import UnifiedSearchResponse, RecommendedPlacesResponse
from services.search_service import TourAPIError, get_recommended_places, get_unified_search

router = APIRouter(prefix="/api", tags=["Search"])

@router.get("/search", response_model=UnifiedSearchResponse)
def search_places(
    keyword: str = Query(..., pattern=r"\S"),
    num_of_rows: int = Query(default=100, ge=1, le=100, alias="numOfRows"),
    page_no: int = Query(default=1, ge=1, alias="pageNo")
):
    try:
        results, total_count = get_unified_search(keyword=keyword, num_of_rows=num_of_rows, page_no=page_no)
    except TourAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail={
            "error": {"code": exc.code, "message": exc.message},
        }) from None
    
    return {
        "keyword": keyword,
        "total_count": total_count,
        "results": results
    }


@router.get("/recommendations", response_model=RecommendedPlacesResponse)
def recommend_places(
    num_of_rows: int = Query(default=4, ge=1, le=20, alias="numOfRows"),
    page_no: int = Query(default=1, ge=1, alias="pageNo"),
    area_code: str | None = Query(default=None, alias="areaCode"),
    sigungu_code: str | None = Query(default=None, alias="sigunguCode"),
    content_type_id: str | None = Query(default=None, alias="contentTypeId"),
):
    try:
        results, total_count = get_recommended_places(
            num_of_rows=num_of_rows,
            page_no=page_no,
            area_code=area_code,
            sigungu_code=sigungu_code,
            content_type_id=content_type_id,
        )
    except TourAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail={
            "error": {"code": exc.code, "message": exc.message},
        }) from None
    return {"total_count": total_count, "results": results}
