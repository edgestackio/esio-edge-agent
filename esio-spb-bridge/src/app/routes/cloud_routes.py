from fastapi import APIRouter, Depends
from app.models.view_models import SpbCloudStatus
from app.depends import get_store, get_mqtt_service

router = APIRouter()

@router.get("/cloud/status", response_model=SpbCloudStatus)
async def cloud_status(
    store=Depends(get_store),
    mqtt=Depends(get_mqtt_service),
):
    status = store.get_cloud_status()
    return SpbCloudStatus(
        mqtt_connected=mqtt.is_connected,
        pending_count=status["pending_count"],
        pending_by_type=status["pending_by_type"],
        oldest_pending_age_seconds=status["oldest_pending_age_seconds"],
    )
