from fastapi import APIRouter, Depends
from app.models.view_models import RegistrationCloudStatus
from app.depends import get_zmq_client, get_registration_service, get_heartbeat_service

router = APIRouter()

@router.get("/cloud/status", response_model=RegistrationCloudStatus)
async def cloud_status(
    zmq=Depends(get_zmq_client),
    reg=Depends(get_registration_service),
    hb=Depends(get_heartbeat_service),
):
    return RegistrationCloudStatus(
        zmq_connected=zmq.is_connected,
        registration_state=reg.state,
        broker_key=None,   # not exposed for security; state is sufficient
        last_heartbeat_seconds_ago=hb.last_heartbeat_seconds_ago(),
    )
