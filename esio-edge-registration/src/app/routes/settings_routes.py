from fastapi import APIRouter, Depends, HTTPException
from app.core.zmq.zmq_client import ZMQClient
from app.services.registration_service import RegistrationService
from app.depends import get_zmq_client, get_registration_service
from app.core.config import get_settings
from app.core.helpers.logging_helpers import get_logger
import httpx

router = APIRouter()
log = get_logger(__name__)


@router.post("/settings/reload", status_code=200)
async def reload_settings(
    zmq: ZMQClient = Depends(get_zmq_client),
    reg: RegistrationService = Depends(get_registration_service),
):
    """Re-fetch ZMQ proxy settings from esio-edge-core and reconnect."""
    s = get_settings()
    try:
        resp = httpx.get(f"{s.core_url}/api/v1/settings", timeout=10)
        resp.raise_for_status()
        node_settings = resp.json()
        zmq_host = node_settings.get("zmq_proxy_host", s.zmq_proxy_host)
        zmq_port = node_settings.get("zmq_proxy_port", s.zmq_proxy_port)
        zmq.stop()
        zmq._host = zmq_host
        zmq._port = zmq_port
        zmq.start()
        return {"reloaded": True, "zmq_host": zmq_host, "zmq_port": zmq_port}
    except httpx.HTTPStatusError as e:
        log.error("ZMQ settings reload failed: core returned error",
                  status=e.response.status_code)
        raise HTTPException(status_code=502,
                            detail=f"Failed to fetch settings from core: HTTP {e.response.status_code}")
    except httpx.RequestError as e:
        log.error("ZMQ settings reload failed: core unreachable", error=str(e))
        raise HTTPException(status_code=503, detail=f"Core unreachable: {e}")
    except Exception as e:
        log.error("ZMQ settings reload failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Reload error: {e}")
