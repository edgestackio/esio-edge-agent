from fastapi import APIRouter, Depends
from app.services.mqtt_service import MQTTService
from app.depends import get_mqtt_service
import httpx

router = APIRouter()


@router.post("/settings/reload", status_code=200)
async def reload_settings(mqtt: MQTTService = Depends(get_mqtt_service)):
    from app.core.config import get_settings
    core_url = get_settings().core_url
    try:
        resp = httpx.get(f"{core_url}/api/v1/settings", timeout=10)
        if resp.status_code == 200:
            s = resp.json()
            mqtt.reconnect_with_settings(
                host=s.get("spb_mqtt_host", "localhost"),
                port=s.get("spb_mqtt_port", 1883),
                auth_strategy=s.get("spb_mqtt_auth_strategy", "none"),
                username=s.get("spb_mqtt_username"),
                password=None,  # password not returned by API for security
            )
    except Exception as e:
        pass
    return {"reloaded": True}
