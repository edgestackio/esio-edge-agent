"""
Timezone injection middleware — per-request timezone context for all esio services.

WHY this file exists:
  All database timestamps are stored in UTC. Presenting them to users requires
  converting to their local timezone. Rather than passing a timezone parameter
  through every function call, this middleware injects the timezone into
  request.scope['timezone'] so it is available anywhere in the request lifecycle
  via Depends(get_timezone).

  Source priority (first wins):
  1. X-Client-Timezone request header (client-supplied, for authenticated users
     whose timezone preference is known).
  2. DEFAULT_TIMEZONE environment variable (service-level default, useful when
     all users share a timezone or the service has no user concept).
  3. 'UTC' if neither is set.

WHEN AUTHENTICATION IS ADDED:
  Replace the header-based lookup with a session or JWT claim lookup so that
  the user's stored timezone preference is used automatically.

SUBSCRIPTION SERVICES NOTE:
  Services with no user context should set DEFAULT_TIMEZONE to the business
  timezone relevant to their processing (e.g., exchange timezone for financial
  data). All timestamps in scheduled job output will then be in that timezone.
"""
import os
import sys
import time
import traceback

from fastapi import Request
from fastapi.responses import Response, JSONResponse
from fastapi.exceptions import HTTPException

from app.depends import DEFAULT_TIMEZONE
from app.core.assertions import ServiceAssertionException


from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)


async def add_timezone(request: Request, call_next):
    # Get timezone from header or use default
    # When authentication is added, can check user's timezone preference
    default_timezone = request.headers.get('X-Client-Timezone', DEFAULT_TIMEZONE)
    request.scope['timezone'] = default_timezone if default_timezone else DEFAULT_TIMEZONE
    response = await call_next(request)
    return response
