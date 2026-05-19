"""
Tenant request context — model and selector strategy.

This module contains:

  Tenant               — the typed identity object placed in request.scope['tenant']
  TenantSelector       — abstract strategy for resolving the tenant
  HeaderTenantSelector — placeholder implementation (X-Tenant-ID header or config default)

EXECUTION ORDER — tenant runs before user, not after:
  Tenant identification is a property of the INBOUND REQUEST (hostname, subdomain,
  API key prefix) — it is known before any user authentication happens. In practice:

    1. Request arrives → TenantMiddleware resolves tenant from hostname
    2. UserMiddleware authenticates the user WITHIN that tenant context
    3. Login flows forward the resolved tenant ID to FusionAuth so it can route
       the authentication to the correct FusionAuth tenant configuration

  The tenant selector must never read from request.scope['user'] because user
  resolution happens after tenant resolution in the middleware stack.

REAL-WORLD IMPLEMENTATION — hostname-based lookup:
  In production, the tenant is typically identified by the hostname (subdomain).
  This requires a database lookup: hostname → tenant record → fusionauth_tenant_id.
  The HeaderTenantSelector below is a placeholder for local/service-to-service use;
  replace it with a HostnameTenantSelector for user-facing deployments.

EXAMPLE — hostname-based selector (production pattern):
  class HostnameTenantSelector(TenantSelector):
      def __init__(self, session_factory: AsyncDBSessionFactory):
          self._session_factory = session_factory

      async def select(self, request: Request) -> Optional[Tenant]:
          hostname = request.headers.get('host', '').split(':')[0]
          async with self._session_factory.session_factory() as session:
              result = await session.execute(
                  select(TenantEntity).where(TenantEntity.hostname == hostname)
              )
              record = result.scalars().first()
          if not record:
              return None
          return Tenant(
              tenant_id=record.tenant_id,
              fusionauth_tenant_id=record.fusionauth_tenant_id,
          )

  Register in app/depends.py:
      @cache
      def get_tenant_selector() -> TenantSelector:
          return HostnameTenantSelector(session_factory=get_db_session_factory())

EXAMPLE — API key prefix selector (B2B SaaS pattern):
  class ApiKeyTenantSelector(TenantSelector):
      async def select(self, request: Request) -> Optional[Tenant]:
          api_key = request.headers.get('X-API-Key', '')
          # API keys are prefixed with tenant slug: "acme_<key>"
          prefix = api_key.split('_')[0] if '_' in api_key else None
          if not prefix:
              return None
          # ... lookup tenant by slug in DB or cache ...
          return Tenant(tenant_id=tenant_id)
"""
from abc import ABC, abstractmethod
from typing import Optional

from fastapi import Request
from pydantic import BaseModel

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class Tenant(BaseModel):
    """The resolved tenant for the current request.

    Populated by TenantSelector.select() and injected into request.scope['tenant']
    by TenantMiddleware. Access in routes and services via Depends(get_tenant).
    """

    tenant_id: str
    """Canonical tenant identifier. Used for data scoping, audit logging,
    and multi-tenant query filters throughout the service."""

    # Extend here as tenant metadata becomes available:
    # fusionauth_tenant_id: Optional[str] = None  — needed for auth routing
    # name: Optional[str] = None
    # tier: Optional[str] = None


# ---------------------------------------------------------------------------
# Selector
# ---------------------------------------------------------------------------

class TenantSelector(ABC):
    """Abstract strategy for resolving the tenant from an inbound request.

    The constructor is the injection point for any dependencies needed
    (database session factory, Redis cache, config values, etc.).

    IMPORTANT: Implementations must not read request.scope['user'] — tenant
    resolution happens before user authentication in the middleware stack.
    """

    @abstractmethod
    async def select(self, request: Request) -> Optional[Tenant]:
        """Resolve and return the Tenant for this request, or None.

        Returns None only when the service has no tenant concept (single-tenant
        deployment with no DEFAULT_TENANT_ID configured) or the tenant cannot
        be identified from the request.
        """
        ...


class HeaderTenantSelector(TenantSelector):
    """Placeholder selector for service-to-service and single-tenant deployments.

    Resolution priority:
      1. X-Tenant-ID request header — explicit override used in service-to-service
         calls where the calling service forwards its tenant context.
      2. default_tenant_id from Settings — single-tenant deployment fallback
         (set DEFAULT_TENANT_ID env var to eliminate per-request header requirement).

    For user-facing multi-tenant deployments, replace this with a hostname-based
    selector that looks up the tenant from the request hostname. See the module
    docstring above for a complete HostnameTenantSelector example.

    Args:
        default_tenant_id: Fallback when no header is present.
    """

    def __init__(self, default_tenant_id: Optional[str] = None):
        self._default_tenant_id = default_tenant_id

    async def select(self, request: Request) -> Optional[Tenant]:
        tenant_id = (
            request.headers.get('X-Tenant-ID')
            or self._default_tenant_id
        )

        if not tenant_id:
            log.debug('No tenant identified — no X-Tenant-ID header and no DEFAULT_TENANT_ID configured')
            return None

        log.debug('Tenant identified', tenant_id=tenant_id)
        return Tenant(tenant_id=tenant_id)
