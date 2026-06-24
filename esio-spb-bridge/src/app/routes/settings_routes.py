from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.services.mqtt_service import MQTTService
from app.depends import get_mqtt_service, get_builder
from app.core.helpers.logging_helpers import get_logger
import httpx

router = APIRouter()
log = get_logger(__name__)


class ReloadBody(BaseModel):
    # Password forwarded by esio-edge-registration from the CONFIG_UPDATE payload.
    # The core settings API omits the password for security, so it must flow
    # through the registration service's bridge-reload call instead.
    spb_mqtt_password: Optional[str] = None


@router.post("/settings/reload", status_code=200)
async def reload_settings(
    body: ReloadBody = ReloadBody(),
    mqtt: MQTTService = Depends(get_mqtt_service),
):
    from app.core.config import get_settings
    core_url = get_settings().core_url
    try:
        # Use the internal full-settings endpoint so we get the MQTT password.
        # body.spb_mqtt_password takes precedence when explicitly provided (CONFIG_UPDATE path);
        # falls back to the stored password from NodeSettings.
        resp = httpx.get(f"{core_url}/api/v1/internal/settings/full", timeout=10)
        resp.raise_for_status()
        s = resp.json()
        password = body.spb_mqtt_password or s.get("spb_mqtt_password")

        # Update SpBBuilder with the current node_id and group_id from NodeSettings.
        # These change after commissioning resets (new broker_key → new spb_node_id).
        # The bridge's SpBBuilder must be updated BEFORE reconnect so the will topic
        # (NDEATH) and NCMD/DCMD subscribe topics use the correct node_id.
        builder = get_builder()
        new_node_id = s.get("spb_node_id") or builder.node_id
        new_group_id = s.get("spb_group_id") or builder.group_id
        if new_node_id != builder.node_id or new_group_id != builder.group_id:
            builder.node_id = new_node_id
            builder.group_id = new_group_id
            log.info("SpBBuilder updated", node_id=new_node_id, group_id=new_group_id)

        mqtt.reconnect_with_settings(
            host=s.get("spb_mqtt_host", "localhost"),
            port=s.get("spb_mqtt_port", 1883),
            auth_strategy=s.get("spb_mqtt_auth_strategy", "none"),
            username=s.get("spb_mqtt_username"),
            password=password,
        )
        return {"reloaded": True}
    except httpx.HTTPStatusError as e:
        log.error("Bridge settings reload failed: core returned error",
                  status=e.response.status_code, url=str(e.request.url))
        raise HTTPException(status_code=502,
                            detail=f"Failed to fetch settings from core: HTTP {e.response.status_code}")
    except httpx.RequestError as e:
        log.error("Bridge settings reload failed: core unreachable", error=str(e))
        raise HTTPException(status_code=503, detail=f"Core unreachable: {e}")
    except Exception as e:
        log.error("Bridge settings reload failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Reload error: {e}")
