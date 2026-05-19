from fastapi import APIRouter, Depends, HTTPException
from app.models.view_models import PublishPayload
from app.services.bridge_service import BridgeService
from app.services.mqtt_service import MQTTService
from app.depends import get_bridge_service, get_mqtt_service
import httpx

router = APIRouter()


@router.post("/publish", status_code=200)
async def publish(
    payload: PublishPayload,
    bridge: BridgeService = Depends(get_bridge_service),
    mqtt: MQTTService = Depends(get_mqtt_service),
):
    bridge.accept_publish(payload.source_id, payload.source_name, payload.tags)
    mqtt.trigger_drain()
    return {"queued": True}


@router.post("/birth/node", status_code=200)
async def birth_node(
    bridge: BridgeService = Depends(get_bridge_service),
    mqtt: MQTTService = Depends(get_mqtt_service),
):
    # Fetch from esio-edge-core
    from app.core.config import get_settings
    core_url = get_settings().core_url
    try:
        resp = httpx.get(f"{core_url}/api/v1/birth/node", timeout=10)
        data = resp.json() if resp.status_code == 200 else {"sources": []}
    except Exception:
        data = {"sources": []}
    bridge.accept_node_birth(data.get("sources", []))
    mqtt.trigger_drain()
    return {"queued": True}


@router.post("/birth/device/{device_id}", status_code=200)
async def birth_device(
    device_id: str,
    bridge: BridgeService = Depends(get_bridge_service),
    mqtt: MQTTService = Depends(get_mqtt_service),
):
    from app.core.config import get_settings
    core_url = get_settings().core_url
    try:
        resp = httpx.get(f"{core_url}/api/v1/birth/device/{device_id}", timeout=10)
        data = resp.json() if resp.status_code == 200 else None
    except Exception:
        data = None
    if data:
        bridge.accept_device_birth(data.get("source", {}))
        mqtt.trigger_drain()
    return {"queued": bool(data)}


@router.post("/death/device/{device_id}", status_code=200)
async def death_device(
    device_id: str,
    bridge: BridgeService = Depends(get_bridge_service),
    mqtt: MQTTService = Depends(get_mqtt_service),
):
    bridge.accept_device_death(device_id)
    mqtt.trigger_drain()
    return {"queued": True}
