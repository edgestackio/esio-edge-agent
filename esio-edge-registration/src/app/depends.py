from typing import Optional
from app.core.zmq.zmq_client import ZMQClient
from app.services.registration_service import RegistrationService
from app.services.heartbeat_service import HeartbeatService
from app.services.command_service import CommandService
from app.services.health_service import HealthService

_zmq_client: Optional[ZMQClient] = None
_registration_service: Optional[RegistrationService] = None
_heartbeat_service: Optional[HeartbeatService] = None
_command_service: Optional[CommandService] = None


def set_zmq_client(c: ZMQClient): global _zmq_client; _zmq_client = c
def set_registration_service(s: RegistrationService): global _registration_service; _registration_service = s
def set_heartbeat_service(s: HeartbeatService): global _heartbeat_service; _heartbeat_service = s
def set_command_service(s: CommandService): global _command_service; _command_service = s


def get_zmq_client() -> ZMQClient:
    if not _zmq_client: raise RuntimeError("ZMQClient not initialized")
    return _zmq_client

def get_registration_service() -> RegistrationService:
    if not _registration_service: raise RuntimeError("RegistrationService not initialized")
    return _registration_service

def get_heartbeat_service() -> HeartbeatService:
    if not _heartbeat_service: raise RuntimeError("HeartbeatService not initialized")
    return _heartbeat_service

def get_health_service() -> HealthService:
    zmq_connected = _zmq_client.is_connected if _zmq_client else False
    state = _registration_service.state if _registration_service else "unregistered"
    return HealthService(zmq_connected=zmq_connected, registration_state=state)
