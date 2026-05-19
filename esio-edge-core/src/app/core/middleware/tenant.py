"""
Tenant context middleware — injects resolved Tenant into every request.

WHY this file exists:
  This middleware is intentionally thin. It owns exactly one responsibility:
  call the injected TenantSelector and place the result in request.scope['tenant'].
  All resolution logic lives in the selector, not here.

  This separation means:
  - Switching tenant resolution strategies requires no middleware changes.
  - The middleware is trivially testable by injecting a mock selector.
  - The middleware is identical in every esio service; only the selector differs.

SEE ALSO:
  app/core/tenant/selector.py — TenantSelector ABC and default HeaderTenantSelector
  app/core/tenant/models.py   — Tenant model
  app/depends.py              — get_tenant(), get_tenant_id(), get_tenant_selector()
"""
import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.middleware.selectors.tenant import TenantSelector
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class TenantMiddleware(BaseHTTPMiddleware):
    """Middleware that resolves and injects the current tenant via a TenantSelector.

    Also binds tenant_id to the structlog context so every downstream log line
    automatically includes the tenant without explicit passing. This enables
    CloudWatch Insights queries like:
        filter tenant_id = "acme-corp" and level = "error"

    Registered in api.py with a concrete TenantSelector instance:

        app.add_middleware(TenantMiddleware, selector=get_tenant_selector())
    """

    def __init__(self, app, selector: TenantSelector):
        super().__init__(app)
        self._selector = selector

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        tenant = await self._selector.select(request)
        request.scope['tenant'] = tenant

        # Bind tenant identity to structlog context so every log line in this
        # request carries tenant_id without callers needing to pass it explicitly.
        if tenant is not None:
            structlog.contextvars.bind_contextvars(tenant_id=tenant.tenant_id)

        response = await call_next(request)
        return response
