"""
Request timing middleware — performance observability for all esio services.

WHY this file exists:
  Every esio service exposes an X-Process-Time response header so that clients,
  API gateways, and monitoring tools can measure per-request latency without
  needing to instrument the service internally.

  This is also used during development to quickly identify slow endpoints before
  they are wired up to a proper APM tool.

  The header value is in seconds (float). Log lines record start/end time as well,
  which can be correlated with request IDs in structured log aggregation.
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


async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    log.debug(f'Start: {start_time}')
    response = await call_next(request)
    end_time = time.time()
    process_time = end_time - start_time
    log.debug(f'Process time: {process_time}, start: {start_time}, end: {end_time}')
    response.headers["X-Process-Time"] = str(process_time)
    return response
