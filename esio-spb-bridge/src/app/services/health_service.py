from app.models.view_models import Health


class HealthService:
    def __init__(self, pending_count: int = 0, mqtt_connected: bool = False):
        self._pending_count = pending_count
        self._mqtt_connected = mqtt_connected

    async def get(self) -> Health:
        return Health(
            status="healthy",
            service="esio-spb-bridge",
            version="0.1.0",
            pending_count=self._pending_count,
            mqtt_connected=self._mqtt_connected,
        )
