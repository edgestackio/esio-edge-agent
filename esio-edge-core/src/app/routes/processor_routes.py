from fastapi import APIRouter, Depends, HTTPException
from app.models.view_models import (
    ProcessorWriteRequest, ProcessorWriteResponse,
    PullRequest, PullResponse, TagPullResult, TagMeasurement,
)
from app.services.processor_service import ProcessorService
from app.depends import get_processor_service

router = APIRouter()


@router.post("/processor/write", response_model=ProcessorWriteResponse)
async def write_tags(
    request: ProcessorWriteRequest,
    service: ProcessorService = Depends(get_processor_service),
):
    return await service.write(request)


@router.post("/processor/pull", response_model=PullResponse)
async def pull_source(
    request: PullRequest,
    service: ProcessorService = Depends(get_processor_service),
):
    """
    Immediately read all tags for a source.
    Fires DATA_COLLECTED (historian + alarm evaluation triggered automatically).
    Returns the raw measurements.
    """
    try:
        result = await service.pull(request.source, save=request.save)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Read failed: {e}")

    tags_out = []
    total_measurements = 0
    for tag in result["tags"]:
        measurements = [
            TagMeasurement(
                raw=m.get("raw"),
                cooked=m.get("cooked"),
                collected=m.get("collected"),
                quality=m.get("quality", 0.0),
                text=m.get("text"),
            )
            for m in tag.get("measurements", [])
        ]
        total_measurements += len(measurements)
        tags_out.append(TagPullResult(
            name=tag.get("name", ""),
            address=tag.get("address"),
            engunit=tag.get("engunit"),
            measurements=measurements,
            errors=tag.get("errors", []),
        ))

    return PullResponse(
        source=request.source,
        channel=result.get("channel"),
        tag_count=len(tags_out),
        measurement_count=total_measurements,
        written_to_historian=result.get("saved", False),
        tags=tags_out,
    )
