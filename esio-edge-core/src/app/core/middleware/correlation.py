"""
Correlation context middleware — injects resolved Correlation into every request.

WHY this file exists:
  This middleware is intentionally thin. It owns exactly one responsibility:
  call the injected CorrelationSelector and place the result in
  request.scope['correlation']. All resolution logic lives in the selector.

  This is identical in structure to UserMiddleware and TenantMiddleware so the
  pattern is consistent across all three request-context concerns.

STRUCTLOG CONTEXT:
  After resolving the correlation, this middleware clears any stale structlog
  context from a previous request, then binds correlation_id and basic request
  metadata. User and Tenant middleware bind their fields after this runs.
  Every subsequent log line in the request carries all bound fields automatically.

SEE ALSO:
  app/core/correlation/selector.py — CorrelationSelector ABC and examples
  app/core/correlation/models.py   — Correlation model
  app/depends.py                   — get_correlation(), get_correlation_id(),
                                     get_correlation_selector()
"""
import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.middleware.selectors.correlation import CorrelationSelector
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

CORRELATION_ID_HEADER = 'X-Correlation-ID'


class CorrelationMiddleware(BaseHTTPMiddleware):
    """Middleware that resolves and injects the current correlation via a CorrelationSelector.

    Registered in api.py with a concrete CorrelationSelector instance:

        app.add_middleware(CorrelationMiddleware, selector=get_correlation_selector())

    The selector is constructed once at startup (see app/depends.py) and reused
    across all requests.
    """

    def __init__(self, app, selector: CorrelationSelector):
        super().__init__(app)
        self._selector = selector

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        correlation = await self._selector.select(request)
        request.scope['correlation'] = correlation

        # Clear stale context from a previous request then bind base request fields.
        # User and Tenant middleware add their fields (user_id, tenant_id) after this.
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            correlation_id=correlation.correlation_id,
            http_method=request.method,
            http_path=str(request.url.path),
        )

        log.debug("Request started")
        response = await call_next(request)
        log.debug("Request completed", http_status=response.status_code)

        # Return the ID so downstream services and clients can propagate it
        response.headers[CORRELATION_ID_HEADER] = correlation.correlation_id
        return response
