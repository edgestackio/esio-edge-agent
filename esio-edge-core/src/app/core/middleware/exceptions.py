"""
Global exception handler middleware — the error boundary for all esio services.

WHY this file exists:
  Services raise exceptions (ServiceAssertionException, HTTPException, or unexpected
  errors) without caring how they are formatted for clients. This middleware sits at
  the outer layer of the stack and converts every exception into a consistent JSON
  structure, so:
  - Client UIs always receive structured errors they can display.
  - Services stay clean (no try/except for formatting, no JSONResponse construction).
  - Error handling behavior is uniform across all esio services.

EXCEPTION HANDLING HIERARCHY:
  1. ServiceAssertionException → returns the embedded status_code + error message.
     Used for business rule violations (record not found, conflict, precondition).
  2. HTTPException → returns status_code + detail. Used for route-level errors like
     explicit 404 raises in route handlers.
  3. Exception (catch-all) → returns 500 with class name and full traceback.
     Provides enough context for debugging without exposing internal paths in prod
     (consider stripping traceback in production deployments).

DESIGN RULE:
  This middleware must remain the outermost BaseHTTPMiddleware in the stack (added
  last in api.py, but wrapping everything). If CORS middleware is added outside it,
  CORS headers will still be set even on error responses because CORS is truly outer.
"""
import sys
import traceback

from fastapi import Request, HTTPException, Response
from fastapi.responses import JSONResponse
from app.core.assertions import ServiceAssertionException


from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)



async def catch_exceptions_middleware(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except ServiceAssertionException as assert_ex:
        log.exception(assert_ex)
        return JSONResponse(
            status_code=assert_ex.status_code,
            content={
                'error': str(assert_ex)
            }
        )
    except HTTPException as http_ex:
        log.exception(http_ex)
        return JSONResponse(
            status_code=http_ex.status_code,
            content={
                'error': http_ex.detail
            },
            headers=http_ex.headers
        )
    except Exception as ex:
        log.exception(ex)
        exc_type, exc_value, exc_traceback = sys.exc_info()
        message = repr(ex).replace('"', '/').replace("\\n", "\n")
        return JSONResponse(
            status_code=500,
            content={
                'error': message,
                'details': {
                    'classname': ex.__class__.__name__,
                    'traceback': [line.replace('"', '`').replace("\n", " ") for line in traceback.format_exception(exc_type, exc_value, exc_traceback)]
                }
            }
        )
