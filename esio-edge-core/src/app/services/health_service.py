"""
Health check service — mandatory system endpoint for all esio services.

WHY this file exists:
  Every esio service — whether it exposes user-facing resources or runs purely
  as a subscription / event stream processor — MUST expose a /health endpoint.
  This service provides the business logic behind that endpoint.

  Health endpoints serve three audiences:
  1. Container orchestrators (Kubernetes liveness/readiness probes).
  2. Load balancers (determining whether to route traffic to this instance).
  3. Operations teams (verifying a deployment succeeded and the service is live).

  A service with no user API surface is still observable and operable because
  this service exists. Removing it would make the service invisible to infrastructure.

EXTENDING HEALTH CHECKS:
  For production services, augment get_application_health_information() to also
  verify external dependencies (database connectivity, queue reachability, etc.)
  and return a degraded status if any dependency is unavailable.
"""
from app.models.view_models import Health
from app.core.helpers.datetime_helpers import now
from app.core.version import VERSION


class HealthService:

    async def get_application_health_information(self, tzname: str = 'UTC') -> Health:
        health = Health(
            status="healthy",
            service="esio-edge-core",
            version=VERSION,
            timestamp=now(tzname=tzname),
        )
        return health
