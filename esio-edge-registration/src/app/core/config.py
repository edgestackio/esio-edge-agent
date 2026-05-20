import os
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
import dotenv as _dotenv

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '../../..'))
_ENV_FILE = os.path.join(_PROJECT_ROOT, '.env')
_dotenv.load_dotenv(_ENV_FILE, override=False)

print(f"[config] project_root : {_PROJECT_ROOT}")
print(f"[config] env_file     : {_ENV_FILE}")
print(f"[config] env_file found: {os.path.exists(_ENV_FILE)}")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_FILE, case_sensitive=False, extra='ignore')

    service_name: str = "esio-edge-registration"
    log_level: str = "DEBUG"
    log_format: str = "dev"

    # esio-edge-core URL (Docker-internal)
    core_url: str = "http://esio-edge-core:8000"

    # esio-spb-bridge URL (Docker-internal) — for settings/reload after CONFIG_UPDATE
    bridge_url: str = "http://esio-spb-bridge:8001"

    # Cloud ZMQ proxy
    zmq_proxy_host: str = "localhost"
    zmq_proxy_port: int = 5555

    # Curve keypair
    curve_key_path: str = "./data/curve.key"        # private key file path
    curve_server_key: str = ""                       # cloud ZMQ proxy's public key (base64)

    # SpB group ID — static env var, NOT in NodeSettings
    spb_group_id: str = "Default"

    # Heartbeat interval in seconds
    heartbeat_interval: int = 30

    # Firmware/software info sent in REGISTER message to the cloud proxy.
    # OEM sets these via env vars at build time — they identify what is running
    # on the edge hardware and are visible to the cloud during commissioning.
    firmware_version: str = "1.0.0"   # FIRMWARE_VERSION — OEM firmware version
    software_version: str = "1.0.0"   # SOFTWARE_VERSION — edge software version
    platform: str = "Edge"            # PLATFORM         — OEM platform identifier


def get_settings() -> Settings:
    return Settings()
