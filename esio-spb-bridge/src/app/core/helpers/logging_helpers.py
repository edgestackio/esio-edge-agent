"""
Centralized structlog configuration for all esio services.

WHY structlog over stdlib logging:
  stdlib logging formats messages as plain strings, which requires regex to parse
  in CloudWatch Logs Insights. structlog emits JSON so every field (tenant_id,
  user_id, correlation_id, account_id, etc.) is a first-class searchable key.

  CloudWatch Insights with JSON:
    fields @timestamp, service, level, event, tenant_id, correlation_id
    | filter level = "error" and tenant_id = "acme-corp"
    | sort @timestamp desc

  With plain-text logs that same query requires slow, fragile regex.

TWO OUTPUT MODES (controlled by LOG_FORMAT env var):
  dev   — colored, human-readable console output for local development
  json  — newline-delimited JSON for production ECS → CloudWatch

STDLIB BRIDGE:
  structlog uses LoggerFactory() so every logger is a real stdlib logger underneath.
  This means uvicorn, SQLAlchemy, and any third-party library that calls
  logging.getLogger() also gets routed through the same ProcessorFormatter pipeline
  and also carries the request context (correlation_id, tenant_id, etc.).

REQUEST CONTEXT (bound once per request in middleware):
  CorrelationMiddleware: correlation_id, http_method, http_path
  UserMiddleware:        user_id  (when auth is implemented)
  TenantMiddleware:      tenant_id (when tenant is identified)
  Every log.info/error/debug call in that request carries all fields automatically.

USAGE (identical to stdlib logging):
    from app.core.helpers.logging_helpers import get_logger
    log = get_logger(__name__)

    log.info("Account created", account_id=123, slug="test-account")
    log.error("Unexpected failure", exc_info=True)
    log.debug("Cache miss", key="session:abc")
"""
import functools
import logging
import sys
from typing import Any

import structlog

from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Service name — resolved once, injected into every log event
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _service_name() -> str:
    return get_settings().service_name


def _add_service(logger: Any, method: str, event_dict: dict) -> dict:
    """Processor: tag every log event with the service name for cross-service filtering."""
    event_dict.setdefault('service', _service_name())
    return event_dict


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _configure_structlog(log_format: str, log_level: str) -> None:
    """Configure structlog and the root stdlib logger. Called once at import."""
    level_int = logging.getLevelName(log_level.upper())

    # Processors shared between structlog-native and stdlib-foreign log records.
    # Must not include any final renderer — that is added by ProcessorFormatter.
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,         # inject per-request context
        _add_service,                                    # inject service name
        structlog.stdlib.add_log_level,                  # 'level' field
        structlog.stdlib.add_logger_name,                # 'logger' field (module path)
        structlog.processors.TimeStamper(fmt="iso"),     # ISO-8601 UTC timestamp
        structlog.stdlib.PositionalArgumentsFormatter(), # handle log.info("hello %s", x)
        structlog.processors.StackInfoRenderer(),        # stack_info= kwarg support
        structlog.processors.UnicodeDecoder(),
    ]

    if log_format == 'dev':
        final_renderer = structlog.dev.ConsoleRenderer(
            colors=True,
            sort_keys=False,
            exception_formatter=structlog.dev.plain_traceback,
        )
    else:
        final_renderer = structlog.processors.JSONRenderer(sort_keys=True)

    # ------------------------------------------------------------------
    # structlog native loggers
    # Route structlog → stdlib → ProcessorFormatter → renderer
    # Using LoggerFactory() means the underlying logger IS a stdlib logger,
    # so add_logger_name works correctly and level filtering is delegated.
    # ------------------------------------------------------------------
    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(level_int),
        cache_logger_on_first_use=True,
    )

    # ------------------------------------------------------------------
    # stdlib root logger — captures uvicorn, SQLAlchemy, third-party libs
    # foreign_pre_chain is applied only to non-structlog (stdlib) records
    # so they also get service name, timestamps, and request context.
    # ------------------------------------------------------------------
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                final_renderer,
            ],
        )
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(log_level.upper())

    # Suppress high-volume access logs unless debugging
    if log_level.upper() not in ('DEBUG', 'NOTSET'):
        logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


# ---------------------------------------------------------------------------
# Initialise once at import time
# ---------------------------------------------------------------------------

_s = get_settings()
_log_format = getattr(_s, 'log_format', 'dev')
_configure_structlog(log_format=_log_format, log_level=_s.log_level)

# Exported for backward compatibility
LOG_LEVEL: str = _s.log_level


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_logger(name: str) -> structlog.BoundLogger:
    """Return a structlog BoundLogger for the given module.

    Drop-in replacement for logging.getLogger(). Existing call sites need no
    changes. Add keyword arguments for structured JSON fields:

        log.info("Account created", account_id=123, tenant_id="acme")

    These become queryable top-level fields in CloudWatch Logs Insights.
    """
    return structlog.get_logger(name)
