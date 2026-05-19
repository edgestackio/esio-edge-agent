"""
All configuration for esio-spb-bridge.
MQTT connection settings are fetched from esio-edge-core at startup (not from env).
Env vars here are bootstrap-only or structural config that doesn't change at runtime.
"""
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

    # Service identity
    service_name: str = "esio-spb-bridge"
    log_level: str = "DEBUG"
    log_format: str = "dev"

    # SpB group ID — static env var set by OEM at install, NOT in NodeSettings
    spb_group_id: str = "Default"

    # esio-edge-core URL (Docker-internal)
    core_url: str = "http://esio-edge-core:8000"

    # PendingStore path
    pending_db_path: str = "./data/pending.db"

    # MQTT defaults (overridden by settings fetched from esio-edge-core at startup)
    spb_mqtt_host: str = "localhost"
    spb_mqtt_port: int = 1883
    spb_mqtt_auth_strategy: str = "none"
    spb_mqtt_username: Optional[str] = None
    spb_mqtt_password: Optional[str] = None

    # Startup
    recreate_db: bool = False


def get_settings() -> Settings:
    return Settings()
