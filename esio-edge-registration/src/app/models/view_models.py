from pydantic import BaseModel


class Health(BaseModel):
    status: str = "healthy"
    service: str = "esio-edge-registration"
    version: str = "0.1.0"
    zmq_connected: bool = False
    registration_state: str = "unregistered"
