"""
esio-spb-bridge FastAPI app.
Lifespan: fetch settings from esio-edge-core → init PendingStore → init SpBBuilder → init MQTTService.
"""
import uvicorn
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI

from app.core.config import get_settings
from app.core.db.pending_store import PendingStore
from app.core.spb.spb_builder import SpBBuilder
from app.services.pending_service import PendingService
from app.services.bridge_service import BridgeService
from app.services.mqtt_service import MQTTService
from app.depends import (
    set_store, set_builder, set_pending_service, set_bridge_service, set_mqtt_service
)
from app.routes.health_routes import router as health_router
from app.routes.publish_routes import router as publish_router
from app.routes.settings_routes import router as settings_router
from app.routes.cloud_routes import router as cloud_router
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    s = get_settings()
    log.info("esio-spb-bridge starting")

    # ── Fetch MQTT settings from esio-edge-core ───────────────────────────────
    mqtt_host = s.spb_mqtt_host
    mqtt_port = s.spb_mqtt_port
    auth_strategy = s.spb_mqtt_auth_strategy
    username = s.spb_mqtt_username
    password = s.spb_mqtt_password
    node_id = "edge-node"  # default until core provides it
    group_id = s.spb_group_id

    try:
        # Use the internal full-settings endpoint to get MQTT credentials including
        # password. The public /api/v1/settings endpoint omits the password for
        # external callers; this endpoint is Docker-internal only.
        resp = httpx.get(f"{s.core_url}/api/v1/internal/settings/full", timeout=5)
        if resp.status_code == 200:
            core_settings = resp.json()
            mqtt_host = core_settings.get("spb_mqtt_host", mqtt_host)
            mqtt_port = core_settings.get("spb_mqtt_port", mqtt_port)
            auth_strategy = core_settings.get("spb_mqtt_auth_strategy", auth_strategy)
            username = core_settings.get("spb_mqtt_username", username)
            password = core_settings.get("spb_mqtt_password", password)
            node_id = core_settings.get("spb_node_id") or node_id
            group_id = core_settings.get("spb_group_id") or group_id
            log.info("Settings fetched from esio-edge-core", mqtt_host=mqtt_host,
                     spb_group_id=group_id, auth_strategy=auth_strategy)
    except Exception as e:
        log.warning("Could not fetch settings from esio-edge-core — using env defaults", error=str(e))

    # ── PendingStore ──────────────────────────────────────────────────────────
    store = PendingStore(db_path=s.pending_db_path)
    store.connect()
    set_store(store)
    log.info("PendingStore connected", path=s.pending_db_path, pending=store.count())

    # ── SpBBuilder ────────────────────────────────────────────────────────────
    builder = SpBBuilder(group_id=group_id, node_id=node_id)
    set_builder(builder)

    # ── Services ──────────────────────────────────────────────────────────────
    pending_svc = PendingService(store=store, builder=builder)
    bridge_svc = BridgeService(pending_service=pending_svc)
    set_pending_service(pending_svc)
    set_bridge_service(bridge_svc)

    # ── MQTTService ───────────────────────────────────────────────────────────
    mqtt_svc = MQTTService(
        store=store, builder=builder, core_url=s.core_url,
        mqtt_host=mqtt_host, mqtt_port=mqtt_port,
        auth_strategy=auth_strategy, username=username, password=password,
    )
    set_mqtt_service(mqtt_svc)
    mqtt_svc.start()
    log.info("esio-spb-bridge ready")

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    mqtt_svc.stop()
    store.close()
    log.info("esio-spb-bridge stopped")


def create_app() -> FastAPI:
    app = FastAPI(title="esio-spb-bridge", version="0.1.0", lifespan=lifespan)
    app.include_router(health_router, prefix="/api/v1", tags=["System"])
    app.include_router(publish_router, prefix="/api/v1", tags=["Bridge"])
    app.include_router(settings_router, prefix="/api/v1", tags=["Settings"])
    app.include_router(cloud_router, prefix="/api/v1", tags=["Cloud"])
    return app


app = create_app()


def main(host: str = "0.0.0.0", port: int = 8001) -> None:
    uvicorn.run("app.api:app", host=host, port=port, reload=False)
