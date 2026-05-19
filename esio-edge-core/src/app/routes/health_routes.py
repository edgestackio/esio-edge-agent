"""
System health endpoint — mandatory for every esio service.

WHY this file exists:
  The /health endpoint is part of the standard esio service contract. Every service
  registers this router, even services that expose no user-facing resources (e.g.,
  pure subscription / event stream processors).

  Container orchestration (Kubernetes), load balancers, and operational dashboards
  all depend on a consistent /api/v1/health endpoint across all esio services.
  Removing or changing this endpoint breaks infrastructure integration.

DO NOT REMOVE this router from api.py even when building a service that has no
other user endpoints. It is the minimal observable surface that every service must
expose for the esio platform to manage it uniformly.
"""
from fastapi import APIRouter, Depends, Request

from app.depends import get_timezone, get_health_service
from app.services.health_service import HealthService
from app.models.view_models import Health

from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)


router = APIRouter()


@router.get("/health", response_model_exclude_none=True, response_model=Health)
async def get_health(
        request: Request,
        tzname: str = Depends(get_timezone),
        health_service: HealthService = Depends(get_health_service)
) -> Health:
    health = await health_service.get_application_health_information(tzname=tzname)
    return health
