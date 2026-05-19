"""
User request context — model and selector strategy.

This module contains:

  User            — the typed identity object placed in request.scope['user']
  UserSelector    — abstract strategy for reading the resolved user identity
  NullUserSelector — default (placeholder until auth is implemented)

WHY this selector does NOT authenticate:
  Authentication is handled upstream (API gateway, dedicated auth middleware,
  FusionAuth/Cognito callback). This selector only READS the already-resolved
  identity from wherever the upstream layer left it. Separating reading from
  validating means the service code never couples to a specific auth provider.

ADDING A CUSTOM SELECTOR:
  Subclass UserSelector, implement async select(request) -> Optional[User],
  and register it in app/depends.py:
      @cache
      def get_user_selector() -> UserSelector:
          return GatewayHeaderUserSelector()

EXAMPLE — read X-User-ID forwarded by an API gateway:
  class GatewayHeaderUserSelector(UserSelector):
      async def select(self, request: Request) -> Optional[User]:
          user_id = request.headers.get('X-User-ID')
          if not user_id:
              return None
          return User(
              user_id=user_id,
              tenant_id=request.headers.get('X-Tenant-ID'),
              roles=request.headers.get('X-User-Roles', '').split(','),
          )

EXAMPLE — read from Starlette session (session-based auth):
  class SessionUserSelector(UserSelector):
      async def select(self, request: Request) -> Optional[User]:
          user_id = request.session.get('user_id')
          if not user_id:
              return None
          return User(user_id=user_id, tenant_id=request.session.get('tenant_id'))
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from fastapi import Request
from pydantic import BaseModel

from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class User(BaseModel):
    """The authenticated user for the current request.

    Populated by UserSelector.select() and injected into request.scope['user']
    by UserMiddleware. Access in routes and services via Depends(get_user).

    Fields are intentionally minimal — extend as your auth provider exposes
    additional claims the service needs.
    """

    user_id: str
    """Canonical user identifier — typically the 'sub' claim from a JWT."""

    tenant_id: Optional[str] = None
    """The tenant this user belongs to. TenantMiddleware reads this when present
    instead of requiring an explicit X-Tenant-ID header."""

    roles: List[str] = []
    """Authorization roles granted to this user. Used with ServiceAssertions.is_allowed()."""

    email: Optional[str] = None
    """User email address, if available from the identity provider."""

    # Extend here as needed:
    # name: Optional[str] = None
    # permissions: List[str] = []


# ---------------------------------------------------------------------------
# Selector
# ---------------------------------------------------------------------------

class UserSelector(ABC):
    """Abstract strategy for reading a resolved user from an incoming request.

    This selector reads credentials — it does not validate or authenticate them.
    The constructor is the injection point for any dependencies needed (session,
    Redis, config) to read from the upstream-resolved credential store.
    """

    @abstractmethod
    async def select(self, request: Request) -> Optional[User]:
        """Read and return the User for this request, or None if unauthenticated."""
        ...


class NullUserSelector(UserSelector):
    """Default selector — always returns None (authentication not yet implemented).

    Replace in app/depends.py with a concrete selector once auth is in place.
    """

    async def select(self, request: Request) -> Optional[User]:
        return None
