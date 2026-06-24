"""
Internal routes for esio-edge-registration.

POST /internal/reset — soft-reset: clear commissioning state, trigger fresh REGISTER.
  Keeps the Curve keypair so the device retains its hardware identity.
  Cloud sees the same curve_public_key, creates a new Node with a new broker_key.
  Used for testing the full manufacturing→claim flow without reflashing.
"""
import httpx
from fastapi import APIRouter, Depends
from app.core.config import get_settings
from app.depends import get_registration_service, get_zmq_client

router = APIRouter()


@router.post("/internal/reset", status_code=200)
async def reset_device(
    reg=Depends(get_registration_service),
    zmq=Depends(get_zmq_client),
):
    """Soft-reset the edge device commissioning state.

    1. Clears commissioning fields in esio-edge-core NodeSettings (via HTTP).
    2. Resets in-memory RegistrationService state to unregistered.
    3. Sends a fresh REGISTER message to the cloud proxy.

    The cloud should also be reset via the cloud-side reset endpoint so the old
    Node record and EMQX credentials are removed before this call.
    """
    s = get_settings()

    # Clear core commissioning fields (dedicated reset endpoint, not settings PATCH)
    try:
        resp = httpx.post(f"{s.core_url}/api/v1/internal/reset", timeout=10)
        core_reset = resp.status_code == 200
    except Exception as e:
        core_reset = False

    # Reset in-memory state
    reg.reset()

    # Send fresh REGISTER — cloud creates a new Node with new broker_key
    payload = reg.build_register_payload(reg._public_key_b64)
    zmq.send("register", "services/registration/register", payload)

    return {
        "reset": True,
        "core_commissioning_cleared": core_reset,
        "register_sent": True,
        "public_key": reg._public_key_b64[:20] + "...",
    }
