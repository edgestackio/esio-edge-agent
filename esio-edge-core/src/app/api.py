"""
FastAPI application composition root for esio-edge-core.

Lifespan implements the 8-step startup sequence:
  1. EventBus instantiate
  2. NodeSettings bootstrap (from env if first boot)
  3. ProcessorFactory register types
  4. Load config / open channels / populate ProcessorList
  5. Register EventBus subscribers
  6. Fire startup events (BIRTH for all devices, SETTINGS_UPDATED, METADATA_UPDATED)
  7. APScheduler start + scan/report jobs from config
  8. FastAPI begins serving
"""
import uvicorn
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.version import VERSION
from app.core.events import EventBus, SETTINGS_UPDATED
from app.core.db.historian import HistorianDB
from app.core.db.database import AsyncDBSessionFactory
from app.core.drivers.processors.processor_factory import ProcessorFactory
from app.core.drivers.processors.processor_list import ProcessorList
from app.core.drivers.processors.mock_processor import MockProcessor
from app.core.drivers.processors.modbus_processor import ModbusTCPProcessor, ModbusSerialProcessor
from app.core.drivers.processors.iot_processor import SimpleIoTProcessor, JSONIoTProcessor
from app.core.drivers.processors.bacnet_processor import BACnetProcessor

from app.core.middleware.correlation import CorrelationMiddleware
from app.core.middleware.exceptions import catch_exceptions_middleware
from app.core.middleware.process_timing import add_process_time_header
from app.core.middleware.tenant import TenantMiddleware
from app.core.middleware.user import UserMiddleware
from app.core.middleware.timezone import add_timezone

from app.depends import (
    get_db_session_factory,
    get_correlation_selector,
    get_tenant_selector,
    get_user_selector,
    set_event_bus,
    set_historian_db,
    set_processor_list,
)

from app.routes.health_routes import router as health_router
from app.routes.settings_routes import router as settings_router
from app.routes.config_routes import router as config_router
from app.routes.birth_routes import router as birth_router
from app.routes.processor_routes import router as processor_router
from app.routes.historian_routes import router as historian_router
from app.routes.cloud_routes import router as cloud_router
from app.routes.internal_routes import router as internal_router

from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    s = get_settings()
    log.info("esio-edge-core starting", version=VERSION)

    # ── Step 1: EventBus ──────────────────────────────────────────────────────
    event_bus = EventBus()
    set_event_bus(event_bus)
    log.info("EventBus initialized")

    # ── Step 2: NodeSettings bootstrap ────────────────────────────────────────
    db_factory = get_db_session_factory()
    async with db_factory.session_factory() as session:
        from app.services.settings_service import SettingsService
        settings_svc = SettingsService(session=session, event_bus=event_bus)
        node_settings = await settings_svc.bootstrap()
        await session.commit()
    log.info("NodeSettings bootstrapped", state=node_settings.registration_state)

    # ── Step 3: ProcessorFactory — register all types ─────────────────────────
    processor_factory = ProcessorFactory()
    processor_factory.register("mock", lambda params: MockProcessor())
    processor_factory.register("modbus_tcp", lambda params: ModbusTCPProcessor())
    processor_factory.register("modbus_serial", lambda params: ModbusSerialProcessor())
    processor_factory.register("iot", lambda params: SimpleIoTProcessor())
    processor_factory.register("json_iot", lambda params: JSONIoTProcessor())
    processor_factory.register("bacnet", lambda params: BACnetProcessor())
    log.info("ProcessorFactory initialized", types=processor_factory.registered_types())

    # ── Step 4: Load config, open enabled channels, populate ProcessorList ────
    processor_list = ProcessorList()
    set_processor_list(processor_list)

    async with db_factory.session_factory() as session:
        from sqlmodel import select
        from app.models.entity_models import ChannelEntity, DriverEntity, ProtocolEntity

        # Load all drivers and protocols into lookup dicts for parameter merging.
        # Merge order (each layer overrides the previous):
        #   driver.parameters → protocol.parameters → channel.parameters
        driver_params: dict[str, dict] = {}
        for d in (await session.execute(select(DriverEntity))).scalars().all():
            driver_params[d.name] = d.parameters or {}

        protocol_params: dict[str, dict] = {}
        for p in (await session.execute(select(ProtocolEntity))).scalars().all():
            protocol_params[p.name] = p.parameters or {}

        result = await session.execute(
            select(ChannelEntity).where(ChannelEntity.enabled == True)
        )
        enabled_channels = result.scalars().all()

        for channel in enabled_channels:
            if not channel.processor:
                continue

            # Build merged parameters: driver → protocol → channel (channel wins)
            merged: dict = {}
            if channel.driver:
                merged.update(driver_params.get(channel.driver, {}))
            if channel.protocol:
                merged.update(protocol_params.get(channel.protocol, {}))
            merged.update(channel.parameters or {})

            if merged != (channel.parameters or {}):
                log.info("Channel params merged",
                         channel=channel.name,
                         driver=channel.driver,
                         protocol=channel.protocol)

            proc = processor_factory.create(channel.processor, merged)
            if proc:
                from app.core.drivers.processors.processor_list import ProcessorDelegate
                delegate = ProcessorDelegate(
                    channel_name=channel.name,
                    processor_type=channel.processor,
                    processor=proc,
                    parameters=merged,
                )
                try:
                    processor_list.add(delegate)
                    log.info("Channel opened", channel=channel.name,
                             processor=channel.processor)
                except Exception as e:
                    # A failed channel open must not crash startup — log and skip.
                    # The channel remains enabled in config; operator can diagnose
                    # via 'config channel show <name>' and fix the connection params.
                    log.warning("Channel failed to open — skipping",
                                channel=channel.name, processor=channel.processor,
                                error=str(e))

    log.info("ProcessorList populated", channels=processor_list.channel_names())

    # ── Step 5: HistorianDB ────────────────────────────────────────────────────
    historian_db = HistorianDB(db_path=s.historian_db_path)
    historian_db.connect()
    set_historian_db(historian_db)
    log.info("HistorianDB connected", path=s.historian_db_path)

    # ── Step 5b: Register EventBus subscribers ────────────────────────────────
    from app.services.historian_service import HistorianService
    from app.services.alarm_service import AlarmService
    from app.services.report_service import ReportService
    from app.services.birth_notification_service import BirthNotificationService
    from app.services.processor_service import ProcessorService
    from app.services.scheduler_service import SchedulerService

    historian_svc = HistorianService(
        historian_db=historian_db,
        event_bus=event_bus,
        retention_days=node_settings.historian_retention_days,
    )
    from app.depends import set_historian_service
    set_historian_service(historian_svc)
    alarm_svc = AlarmService(event_bus=event_bus, db_factory=db_factory)
    report_svc = ReportService(event_bus=event_bus, db_factory=db_factory)
    birth_svc = BirthNotificationService(event_bus=event_bus)
    processor_svc = ProcessorService(
        processor_list=processor_list,
        event_bus=event_bus,
        db_factory=db_factory,
    )

    log.info("EventBus subscribers registered")

    # ── Step 6: APScheduler ───────────────────────────────────────────────────
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    scheduler = AsyncIOScheduler()

    async with db_factory.session_factory() as session:
        from app.services.scheduler_service import SchedulerService
        scheduler_svc = SchedulerService(event_bus=event_bus, scheduler=scheduler)
        scheduler_svc.add_retention_sweep(historian_svc.run_retention_sweep)

        # Create scan/report jobs for all enabled sources
        from app.models.entity_models import SourceEntity
        from sqlmodel import select as sql_select
        from app.core.events import SCHEDULE_UPDATED
        result = await session.execute(
            sql_select(SourceEntity).where(SourceEntity.enabled == True)
        )
        enabled_sources = result.scalars().all()
        for source in enabled_sources:
            await event_bus.publish(SCHEDULE_UPDATED, {
                "source_id": source.id,
                "source_name": source.name,
                "scan_rate": source.parameters.get("scan_rate") if source.parameters else None,
                "report_rate": source.parameters.get("report_rate") if source.parameters else None,
                "enabled": True,
            })

    scheduler.start()
    log.info("APScheduler started")

    # ── Step 7: Fire startup events ───────────────────────────────────────────
    await event_bus.publish(SETTINGS_UPDATED, {"changed_keys": ["startup"]})
    log.info("Startup events fired")
    log.info("esio-edge-core ready", version=VERSION)

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    log.info("esio-edge-core shutting down")
    scheduler.shutdown(wait=False)
    processor_list.shutdown_all()
    historian_db.close()
    log.info("esio-edge-core stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title="esio-edge-core",
        version=VERSION,
        description="ESIO Edge Core Service",
        lifespan=lifespan,
    )

    s = get_settings()

    # Middleware — add_middleware() is a LIFO stack; last added = outermost = first to execute.
    # Execution order (request →): CORS → Exceptions → Timing → Session → Correlation → Tenant → User → Timezone

    # 1 — Timezone (innermost). Reads X-Client-Timezone header; writes request.scope['timezone'].
    app.add_middleware(BaseHTTPMiddleware, dispatch=add_timezone)

    # 2 — User. Writes request.scope['user']; binds user_id to structlog context.
    app.add_middleware(UserMiddleware, selector=get_user_selector())

    # 3 — Tenant. Writes request.scope['tenant']; binds tenant_id to structlog context.
    app.add_middleware(TenantMiddleware, selector=get_tenant_selector())

    # 4 — Correlation. Clears structlog context, binds correlation_id + request metadata.
    app.add_middleware(CorrelationMiddleware, selector=get_correlation_selector())

    # 5 — Session. Provides request.session cookie store.
    secret_key = getattr(s, "secret_key", None) or "edge-secret-key"
    app.add_middleware(SessionMiddleware, secret_key=secret_key)

    # 6 — Process timing. Adds X-Process-Time header and logs request duration.
    app.add_middleware(BaseHTTPMiddleware, dispatch=add_process_time_header)

    # 7 — Exception catching. Converts any unhandled exception into a structured JSON response.
    app.add_middleware(BaseHTTPMiddleware, dispatch=catch_exceptions_middleware)

    # 8 — CORS (outermost). Handles preflight and adds Access-Control-* headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(health_router, prefix="/api/v1", tags=["System"])
    app.include_router(settings_router, prefix="/api/v1", tags=["Settings"])
    app.include_router(config_router, prefix="/api/v1", tags=["Configuration"])
    app.include_router(birth_router, prefix="/api/v1", tags=["SpB Birth"])
    app.include_router(processor_router, prefix="/api/v1", tags=["Processor"])
    app.include_router(historian_router, prefix="/api/v1", tags=["Historian"])
    app.include_router(cloud_router, prefix="/api/v1", tags=["Cloud"])
    app.include_router(internal_router, prefix="/api/v1", tags=["Internal"])

    return app


app = create_app()


def main(host: str = "0.0.0.0", port: int = 8000) -> None:
    uvicorn.run(
        "app.api:app",
        host=host,
        port=port,
        reload=False,
        proxy_headers=True,
    )
