import httpx
from fastapi import APIRouter
from app.core.config import get_settings
from app.models.view_models import CloudStatus, DataPlaneStatus, ControlPlaneStatus

router = APIRouter()


@router.get("/cloud/status", response_model=CloudStatus)
async def cloud_status():
    """
    Aggregate cloud connectivity status from both sidecars.
    Data plane  → esio-spb-bridge  (MQTT + pending SpB messages)
    Control plane → esio-edge-registration  (ZMQ + registration state)
    """
    s = get_settings()
    data_plane = DataPlaneStatus()
    control_plane = ControlPlaneStatus()

    async with httpx.AsyncClient(timeout=5.0) as client:
        # Data plane
        try:
            resp = await client.get(f"{s.spb_bridge_url}/api/v1/cloud/status")
            if resp.status_code == 200:
                d = resp.json()
                data_plane = DataPlaneStatus(
                    mqtt_connected=d.get("mqtt_connected", False),
                    pending_count=d.get("pending_count", 0),
                    pending_by_type=d.get("pending_by_type", {}),
                    oldest_pending_age_seconds=d.get("oldest_pending_age_seconds"),
                )
            else:
                data_plane.error = f"HTTP {resp.status_code}"
        except Exception as e:
            data_plane.error = str(e)

        # Control plane
        try:
            resp = await client.get(f"{s.registration_url}/api/v1/cloud/status")
            if resp.status_code == 200:
                d = resp.json()
                control_plane = ControlPlaneStatus(
                    zmq_connected=d.get("zmq_connected", False),
                    registration_state=d.get("registration_state", "unregistered"),
                    last_heartbeat_seconds_ago=d.get("last_heartbeat_seconds_ago"),
                )
            else:
                control_plane.error = f"HTTP {resp.status_code}"
        except Exception as e:
            control_plane.error = str(e)

    return CloudStatus(data_plane=data_plane, control_plane=control_plane)
