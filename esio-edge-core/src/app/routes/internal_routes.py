"""
Internal routes for esio-edge-core.

POST /internal/reset              — clear commissioning fields in NodeSettings.
GET  /internal/settings/full      — return full NodeSettings including sensitive fields
                                    (password, TLS keys). Docker-internal only — never
                                    exposed through Caddy to external callers.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.depends import get_db_session, get_event_bus
from app.models.entity_models import NodeSettings
from app.services.settings_service import SettingsService

router = APIRouter()


@router.get("/internal/settings/full", status_code=200)
async def get_full_settings(
    session: AsyncSession = Depends(get_db_session),
):
    """Return full NodeSettings including sensitive fields (MQTT password, TLS keys).

    Called by esio-spb-bridge on startup to obtain MQTT credentials so it can
    connect to the cloud broker even after a container restart.

    This endpoint is Docker-internal only and must never be exposed through
    the external Caddy reverse proxy.
    """
    result = await session.execute(select(NodeSettings).where(NodeSettings.id == 1))
    ns = result.scalars().first()
    if not ns:
        return {}
    return {
        "spb_mqtt_host": ns.spb_mqtt_host,
        "spb_mqtt_port": ns.spb_mqtt_port,
        "spb_mqtt_auth_strategy": ns.spb_mqtt_auth_strategy,
        "spb_mqtt_username": ns.spb_mqtt_username,
        "spb_mqtt_password": ns.spb_mqtt_password,
        "spb_mqtt_tls_ca_cert": ns.spb_mqtt_tls_ca_cert,
        "spb_mqtt_tls_client_cert": ns.spb_mqtt_tls_client_cert,
        "spb_mqtt_tls_client_key": ns.spb_mqtt_tls_client_key,
        "spb_group_id": ns.spb_group_id,
        "spb_node_id": ns.spb_node_id,
        "registration_state": ns.registration_state,
        "broker_key": ns.broker_key,
    }


@router.post("/internal/reset", status_code=200)
async def reset_commissioning(
    session: AsyncSession = Depends(get_db_session),
):
    """Clear commissioning fields (curve_public_key, broker_key, spb_node_id,
    unit_id, registration_state) so the device starts the registration flow
    fresh on next ZMQ connect.

    Operator settings (MQTT, ZMQ proxy, historian retention) are preserved.
    """
    svc = SettingsService(session=session, event_bus=get_event_bus())
    await svc.reset_commissioning()
    return {"reset": True}
