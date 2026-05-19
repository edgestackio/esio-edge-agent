"""
Correlation request context — model and selector strategy.

Correlation is the mechanism that ties every log line, every downstream call,
and every error trace for a single logical request together across all esio
services. This module contains:

  Correlation            — the typed context object placed in request.scope['correlation']
  CorrelationSelector    — abstract strategy for resolving the correlation
  HeaderCorrelationSelector — default implementation (X-Correlation-ID header or UUID)

WHY model and selector live in the same file:
  The model IS the output of the selector — they are inseparable. Keeping them
  together makes it trivially clear what each selector implementation produces
  and prevents the two halves from drifting apart.

ADDING A CUSTOM SELECTOR:
  Subclass CorrelationSelector, implement async select(request) -> Correlation,
  and register it in app/depends.py:
      @cache
      def get_correlation_selector() -> CorrelationSelector:
          return MyCustomCorrelationSelector()

EXAMPLE — AWS API Gateway request ID:
  class ApiGatewayCorrelationSelector(CorrelationSelector):
      async def select(self, request: Request) -> Correlation:
          correlation_id = (
              request.headers.get('X-Correlation-ID')
              or request.headers.get('X-Amzn-Request-Id')
              or str(uuid.uuid4())
          )
          return Correlation(correlation_id=correlation_id)

EXAMPLE — OpenTelemetry traceparent header:
  class TraceParentCorrelationSelector(CorrelationSelector):
      async def select(self, request: Request) -> Correlation:
          traceparent = request.headers.get('traceparent', '')
          # traceparent format: 00-<trace_id>-<span_id>-<flags>
          parts = traceparent.split('-')
          correlation_id = parts[1] if len(parts) >= 4 else str(uuid.uuid4())
          return Correlation(correlation_id=correlation_id)
"""
import uuid
from abc import ABC, abstractmethod

from fastapi import Request
from pydantic import BaseModel

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class Correlation(BaseModel):
    """The correlation context for the current request.

    Populated by CorrelationSelector.select() and injected into
    request.scope['correlation'] by CorrelationMiddleware. Access in routes
    and services via Depends(get_correlation) or Depends(get_correlation_id).
    """

    correlation_id: str
    """Unique identifier linking all log lines for this request across every
    esio service. Propagated via the X-Correlation-ID header."""

    # Extend here when OpenTelemetry tracing is adopted:
    # trace_id: Optional[str] = None
    # span_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Selector
# ---------------------------------------------------------------------------

class CorrelationSelector(ABC):
    """Abstract strategy for resolving the correlation context from a request.

    Unlike UserSelector and TenantSelector, select() always returns a Correlation
    — never None — because every request must have a correlation context.
    """

    @abstractmethod
    async def select(self, request: Request) -> Correlation:
        """Resolve and return the Correlation for this request.

        Must never return None — generate a new ID if no upstream ID is present.
        """
        ...


class HeaderCorrelationSelector(CorrelationSelector):
    """Default selector — reads X-Correlation-ID header or generates a UUID.

    Resolution priority:
      1. X-Correlation-ID request header — propagated from an upstream service or gateway.
      2. New UUID4 — generated for requests with no upstream correlation context.
    """

    HEADER = 'X-Correlation-ID'

    async def select(self, request: Request) -> Correlation:
        correlation_id = request.headers.get(self.HEADER) or str(uuid.uuid4())
        log.debug("Correlation resolved", correlation_id=correlation_id,
                  propagated=self.HEADER in request.headers)
        return Correlation(correlation_id=correlation_id)
