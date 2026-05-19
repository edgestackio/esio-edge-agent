from fastapi import APIRouter, Depends
from app.models.view_models import Health
from app.services.health_service import HealthService
from app.depends import get_health_service

router = APIRouter()

@router.get("/health", response_model=Health)
async def health(service: HealthService = Depends(get_health_service)):
    return await service.get()
