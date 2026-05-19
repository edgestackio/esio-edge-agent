"""
Application-level dependency injection registry.

WHY this file exists:
  All service construction and configuration resolution happens here. Routes and
  other consumers declare what they need via FastAPI Depends(); this file owns
  how those needs are satisfied. This is the Dependency Inversion Principle in
  practice: high-level modules (routes) depend on abstractions (Depends(get_x)),
  not on concrete construction logic.

TWO-LEVEL DI HIERARCHY:
  - core/depends.py  → infrastructure singletons (edge-specific)
                       cached across the process lifetime
  - this file        → application services and request-scoped dependencies
                       services are created per-request; config getters are cached

ADDING A NEW SERVICE:
  1. Import your service class and its transformer/dependencies.
  2. Add a get_<service>() function that constructs it with injected dependencies.
  3. Use Depends(get_<service>) in your route handler — never construct services
     directly in routes.
"""
from functools import cache
from typing import AsyncGenerator, Optional
from fastapi import Request, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.middleware.selectors.correlation import Correlation
from app.core.middleware.selectors.correlation import CorrelationSelector, HeaderCorrelationSelector
from app.core.db.database import AsyncDBSessionFactory
from app.core.middleware.selectors.tenant import Tenant
from app.core.middleware.selectors.tenant import TenantSelector, HeaderTenantSelector
from app.core.middleware.selectors.user import User
from app.core.middleware.selectors.user import UserSelector, NullUserSelector
from app.services.health_service import HealthService
from app.core.events import EventBus
from app.core.db.historian import HistorianDB
from app.core.drivers.processors.processor_list import ProcessorList
from app.services.settings_service import SettingsService
from app.services.config_service import ConfigService
from app.services.processor_service import ProcessorService

from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)

# Module-level alias — middleware that imports DEFAULT_TIMEZONE directly from
# this module continues to work without change.
# Edge core has no user concept; all timestamps default to UTC.
DEFAULT_TIMEZONE = 'UTC'


@cache
def get_database_url() -> str:
    url = get_settings().app_db_url
    if not url:
        raise ValueError(
            "APP_DB_URL is not set. Add it to your .env file or environment. "
            "Example: APP_DB_URL=sqlite:///./data/config.db"
        )
    return url


@cache
def get_db_session_factory() -> AsyncDBSessionFactory:
    """Return the process-lifetime async session factory (cached singleton)."""
    return AsyncDBSessionFactory(database_url=get_database_url())


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an AsyncSession for the current request.

    The session is committed on clean exit and rolled back on exception.
    The async context manager on session_factory() guarantees await session.close()
    is called even if an exception escapes — no connections are ever left open.
    """
    async with get_db_session_factory().session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_timezone(request: Request) -> str:
    """Extract the request-scoped timezone injected by timezone middleware."""
    timezone = request.scope.get('timezone', DEFAULT_TIMEZONE)
    return timezone or 'UTC'


def get_correlation(request: Request) -> Optional[Correlation]:
    """Return the resolved Correlation object injected by CorrelationMiddleware."""
    return request.scope.get('correlation')


def get_correlation_id(request: Request) -> Optional[str]:
    """Convenience shortcut — return just the correlation_id string."""
    correlation = request.scope.get('correlation')
    return correlation.correlation_id if correlation else None


@cache
def get_correlation_selector() -> CorrelationSelector:
    """Return the application-wide CorrelationSelector singleton."""
    return HeaderCorrelationSelector()


def get_tenant(request: Request) -> Optional[Tenant]:
    """Return the resolved Tenant object injected by TenantMiddleware."""
    return request.scope.get('tenant')


def get_tenant_id(request: Request) -> Optional[str]:
    """Convenience shortcut — return just the tenant_id string."""
    tenant = request.scope.get('tenant')
    return tenant.tenant_id if tenant else None


def get_user(request: Request) -> Optional[User]:
    """Return the resolved User object injected by UserMiddleware."""
    return request.scope.get('user')


@cache
def get_user_selector() -> UserSelector:
    """Return the application-wide UserSelector singleton.

    Edge core has no user authentication — NullUserSelector is correct.
    Replace when a management auth layer is added.
    """
    return NullUserSelector()


@cache
def get_tenant_selector() -> TenantSelector:
    """Return the application-wide TenantSelector singleton.

    Edge core is single-node, single-tenant — no X-Tenant-ID header required.
    """
    return HeaderTenantSelector(default_tenant_id=None)


def get_health_service() -> HealthService:
    return HealthService()


# ── Module-level singletons set during api.py lifespan startup ────────────────

_event_bus: Optional[EventBus] = None
_historian_db: Optional[HistorianDB] = None
_processor_list: Optional[ProcessorList] = None

from app.services.historian_service import HistorianService as _HistorianService

_historian_service: Optional[_HistorianService] = None

def set_historian_service(s: _HistorianService) -> None:
    global _historian_service
    _historian_service = s

def get_historian_service() -> _HistorianService:
    if _historian_service is None:
        raise RuntimeError("HistorianService not initialized")
    return _historian_service


def set_event_bus(bus: EventBus) -> None:
    global _event_bus
    _event_bus = bus


def set_historian_db(db: HistorianDB) -> None:
    global _historian_db
    _historian_db = db


def set_processor_list(pl: ProcessorList) -> None:
    global _processor_list
    _processor_list = pl


def get_event_bus() -> EventBus:
    if _event_bus is None:
        raise RuntimeError("EventBus not initialized — call set_event_bus() in lifespan startup")
    return _event_bus


def get_historian_db() -> HistorianDB:
    if _historian_db is None:
        raise RuntimeError("HistorianDB not initialized — call set_historian_db() in lifespan startup")
    return _historian_db


def get_processor_list() -> ProcessorList:
    if _processor_list is None:
        raise RuntimeError("ProcessorList not initialized — call set_processor_list() in lifespan startup")
    return _processor_list


def get_settings_service(
    session: AsyncSession = Depends(get_db_session),
) -> SettingsService:
    return SettingsService(session=session, event_bus=get_event_bus())


def get_config_service(
    session: AsyncSession = Depends(get_db_session),
) -> ConfigService:
    return ConfigService(session=session, event_bus=get_event_bus())


def get_processor_service(
    session: AsyncSession = Depends(get_db_session),
) -> ProcessorService:
    return ProcessorService(
        processor_list=get_processor_list(),
        event_bus=get_event_bus(),
        session=session,
    )
