from app.models.view_models import Health


class HealthService:
    def __init__(self, zmq_connected: bool = False, registration_state: str = "unregistered"):
        self._zmq_connected = zmq_connected
        self._registration_state = registration_state

    async def get(self) -> Health:
        return Health(
            status="healthy",
            service="esio-edge-registration",
            version="0.1.0",
            zmq_connected=self._zmq_connected,
            registration_state=self._registration_state,
        )
