from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from app.models.view_models import HistorianQueryResponse, HistorianEntry
from app.services.historian_service import HistorianService
from app.depends import get_historian_service

router = APIRouter()


@router.get("/historian/values", response_model=HistorianQueryResponse)
async def query_historian(
    source: str = Query(..., description="Source name"),
    tag: Optional[str] = Query(None, description="Tag name filter"),
    limit: int = Query(20, ge=1, le=500, description="Max records"),
    historian: HistorianService = Depends(get_historian_service),
):
    """
    Query recent historian measurements for a source.
    Results are ordered newest-first.
    """
    rows = historian.query_recent(source_name=source, tag_name=tag, limit=limit)
    entries = [
        HistorianEntry(
            source_name=r["source_name"],
            tag_name=r["tag_name"],
            collected=r["collected"],
            raw=r["raw"],
            cooked=r["cooked"],
            quality=r["quality"],
        )
        for r in rows
    ]
    return HistorianQueryResponse(
        source=source,
        tag=tag,
        limit=limit,
        count=len(entries),
        entries=entries,
    )
