"""
User context middleware — injects resolved User into every request.

WHY this file exists:
  This middleware is intentionally thin. It owns exactly one responsibility:
  call the injected UserSelector and place the result in request.scope['user'].
  All credential-reading logic lives in the selector, not here.

  This separation means:
  - Switching identity sources (session, gateway header, scope key) requires
    no middleware changes — only a new selector registered in depends.py.
  - The middleware is trivially testable by injecting a mock selector.
  - The middleware is identical in every esio service; only the selector differs.

SEE ALSO:
  app/core/user/selector.py — UserSelector ABC, NullUserSelector, and examples
  app/core/user/models.py   — User model
  app/depends.py            — get_user(), get_user_selector()
"""
import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.middleware.selectors.user import UserSelector
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class UserMiddleware(BaseHTTPMiddleware):
    """Middleware that reads and injects the current user via a UserSelector.

    Also binds user_id to the structlog context so every downstream log line
    automatically includes the authenticated user without explicit passing.

    Registered in api.py with a concrete UserSelector instance:

        app.add_middleware(UserMiddleware, selector=get_user_selector())
    """

    def __init__(self, app, selector: UserSelector):
        super().__init__(app)
        self._selector = selector

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        user = await self._selector.select(request)
        request.scope['user'] = user

        # Bind user identity to structlog context so every log line in this
        # request carries user_id without callers needing to pass it explicitly.
        if user is not None:
            structlog.contextvars.bind_contextvars(user_id=user.user_id)

        response = await call_next(request)
        return response
