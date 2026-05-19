from fastapi import APIRouter, Depends, HTTPException
from app.models.view_models import NodeSettingsResponse, NodeSettingsUpdate
from app.services.settings_service import SettingsService
from app.depends import get_settings_service

router = APIRouter()


@router.get("/settings", response_model=NodeSettingsResponse)
async def get_settings(service: SettingsService = Depends(get_settings_service)):
    result = await service.get()
    if not result:
        raise HTTPException(status_code=404, detail="NodeSettings not found")
    return result


@router.patch("/settings", response_model=NodeSettingsResponse)
async def update_settings(
    model: NodeSettingsUpdate,
    service: SettingsService = Depends(get_settings_service),
):
    result = await service.update(model)
    if not result:
        raise HTTPException(status_code=404, detail="NodeSettings not found")
    return result
