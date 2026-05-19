from fastapi import APIRouter, Depends
from app.core.zmq.zmq_client import ZMQClient
from app.services.registration_service import RegistrationService
from app.depends import get_zmq_client, get_registration_service
from app.core.config import get_settings
import httpx

router = APIRouter()


@router.post("/settings/reload", status_code=200)
async def reload_settings(
    zmq: ZMQClient = Depends(get_zmq_client),
    reg: RegistrationService = Depends(get_registration_service),
):
    """Re-fetch ZMQ proxy settings from esio-edge-core and reconnect."""
    s = get_settings()
    try:
        resp = httpx.get(f"{s.core_url}/api/v1/settings", timeout=10)
        if resp.status_code == 200:
            node_settings = resp.json()
            zmq_host = node_settings.get("zmq_proxy_host", s.zmq_proxy_host)
            zmq_port = node_settings.get("zmq_proxy_port", s.zmq_proxy_port)
            # Reconnect with updated proxy address
            zmq.stop()
            zmq._host = zmq_host
            zmq._port = zmq_port
            zmq.start()
    except Exception as e:
        pass
    return {"reloaded": True}
