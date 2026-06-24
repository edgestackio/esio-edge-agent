"""
esio-edge-registration FastAPI app.

Lifespan:
1. Load/generate Curve keypair
2. Init services (registration, heartbeat, command)
3. Init ZMQClient with message dispatcher
4. Start ZMQ connection (outward to cloud proxy)
5. Start heartbeat thread
"""
import uvicorn
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.zmq.curve_keys import CurveKeys
from app.core.zmq.zmq_client import ZMQClient
from app.services.registration_service import RegistrationService
from app.services.heartbeat_service import HeartbeatService
from app.services.command_service import CommandService
from app.depends import (
    set_zmq_client, set_registration_service,
    set_heartbeat_service, set_command_service,
)
from app.routes.health_routes import router as health_router
from app.routes.settings_routes import router as settings_router
from app.routes.cloud_routes import router as cloud_router
from app.routes.internal_routes import router as internal_router
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


def _make_dispatcher(reg_svc: RegistrationService, cmd_svc: CommandService,
                     zmq_client: ZMQClient, public_key_b64: str):
    """Return the on_message callback for ZMQClient."""
    def on_message(msg: dict) -> None:
        mtype = msg.get("mtype", "")
        payload = msg.get("payload", {})

        if mtype == "connected":
            # Send REGISTER on every connect
            register_payload = reg_svc.on_connected(public_key_b64)
            zmq_client.send("register", "services/registration/register", register_payload)
            log.info("REGISTER sent")

        elif mtype == "register_ack":
            reg_svc.handle_register_ack(payload)

        elif mtype == "config_update":
            reg_svc.handle_config_update(payload)

        elif mtype == "command":
            cmd_svc.handle(msg)

        else:
            log.debug("ZMQ message received", mtype=mtype)

    return on_message


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    s = get_settings()
    log.info("esio-edge-registration starting")

    # ── Step 1: Curve keypair ─────────────────────────────────────────────────
    curve_keys = CurveKeys(key_path=s.curve_key_path)
    keypair = curve_keys.load_or_generate()
    log.info("Curve keypair ready", public_key=keypair.public_key_b64[:20] + "...")

    # Mirror the public key into NodeSettings so esio-edge-core (and the cloud
    # terminal) can always read the device's permanent hardware identity.
    # This is idempotent — the key is stable across restarts.
    try:
        import httpx as _httpx
        _httpx.patch(
            f"{s.core_url}/api/v1/settings",
            json={"curve_public_key": keypair.public_key_b64},
            timeout=10,
        )
        log.info("Curve public key stored in NodeSettings")
    except Exception as e:
        log.warning("Could not store curve_public_key in NodeSettings", error=str(e))

    # ── Step 2: Services ──────────────────────────────────────────────────────
    reg_svc = RegistrationService(
        core_url=s.core_url,
        bridge_url=s.bridge_url,
        spb_group_id=s.spb_group_id,
        firmware_version=s.firmware_version,
        software_version=s.software_version,
        platform=s.platform,
        public_key_b64=keypair.public_key_b64,
    )
    set_registration_service(reg_svc)

    # ZMQ client placeholder needed before dispatcher
    zmq_client = ZMQClient(
        proxy_host=s.zmq_proxy_host,
        proxy_port=s.zmq_proxy_port,
        public_key=keypair.public_key,
        private_key=keypair.private_key,
        server_key=s.curve_server_key if s.curve_server_key else None,
    )

    cmd_svc = CommandService(core_url=s.core_url, send_fn=zmq_client.send)
    set_command_service(cmd_svc)

    # Wire dispatcher now that all services exist
    zmq_client._on_message = _make_dispatcher(reg_svc, cmd_svc, zmq_client, keypair.public_key_b64)
    set_zmq_client(zmq_client)

    hb_svc = HeartbeatService(
        core_url=s.core_url,
        send_fn=zmq_client.send,
        interval_seconds=s.heartbeat_interval,
    )
    set_heartbeat_service(hb_svc)

    # ── Step 3: Start ZMQ + heartbeat ────────────────────────────────────────
    zmq_client.start()
    hb_svc.start()
    log.info("esio-edge-registration ready",
             zmq_host=s.zmq_proxy_host, zmq_port=s.zmq_proxy_port)

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    hb_svc.stop()
    zmq_client.stop()
    log.info("esio-edge-registration stopped")


def create_app() -> FastAPI:
    app = FastAPI(title="esio-edge-registration", version="0.1.0", lifespan=lifespan)
    app.include_router(health_router, prefix="/api/v1", tags=["System"])
    app.include_router(settings_router, prefix="/api/v1", tags=["Settings"])
    app.include_router(cloud_router, prefix="/api/v1", tags=["Cloud"])
    app.include_router(internal_router, prefix="/api/v1", tags=["Internal"])
    return app


app = create_app()


def main(host: str = "0.0.0.0", port: int = 8002) -> None:
    uvicorn.run("app.api:app", host=host, port=port, reload=False)
