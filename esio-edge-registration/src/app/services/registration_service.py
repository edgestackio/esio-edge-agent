"""
RegistrationService — handles the device registration protocol.

States: unregistered → pending → registered → claimed
On ZMQ connect: sends REGISTER message.
On REGISTER_ACK: stores broker_key + spb_node_id via esio-edge-core API.
On CONFIG_UPDATE: updates settings on esio-edge-core and reloads bridge.
"""
import httpx
from typing import Optional
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class RegistrationService:
    def __init__(
        self,
        core_url: str,
        bridge_url: str,
        spb_group_id: str,
        firmware_version: str = "1.0.0",
        software_version: str = "0.1.0",
        platform: str = "linux",
    ):
        self._core_url = core_url
        self._bridge_url = bridge_url
        self._spb_group_id = spb_group_id
        self._firmware_version = firmware_version
        self._software_version = software_version
        self._platform = platform
        self._state = "unregistered"

    @property
    def state(self) -> str:
        return self._state

    def build_register_payload(self, public_key_b64: str) -> dict:
        """Build the REGISTER message payload."""
        return {
            "firmware_version": self._firmware_version,
            "software_version": self._software_version,
            "platform": self._platform,
            "spb_group_id": self._spb_group_id,
            "curve_public_key": public_key_b64,
        }

    def on_connected(self, public_key_b64: str) -> dict:
        """Called when ZMQ connects. Returns the REGISTER payload to send."""
        log.info("RegistrationService sending REGISTER", state=self._state)
        return self.build_register_payload(public_key_b64)

    def handle_register_ack(self, payload: dict) -> None:
        """Handle REGISTER_ACK from cloud proxy."""
        broker_key = payload.get("broker_key")
        spb_node_id = payload.get("spb_node_id")
        state = payload.get("state", "pending")

        log.info("RegistrationService REGISTER_ACK received",
                 broker_key=broker_key, spb_node_id=spb_node_id, state=state)

        # Store in NodeSettings via esio-edge-core
        update_data = {}
        if broker_key:
            update_data["broker_key"] = broker_key  # note: NodeSettings doesn't have this as a settings field
        if spb_node_id:
            update_data["spb_node_id"] = spb_node_id

        if update_data:
            try:
                resp = httpx.patch(f"{self._core_url}/api/v1/settings",
                                   json=update_data, timeout=10)
                if resp.status_code == 200:
                    log.info("RegistrationService stored ACK data in NodeSettings")
                else:
                    log.warning("RegistrationService failed to store ACK",
                                status=resp.status_code)
            except Exception as e:
                log.warning("RegistrationService could not reach core", error=str(e))

        self._state = state
        log.info("RegistrationService state", state=self._state)

    def handle_config_update(self, payload: dict) -> None:
        """Handle CONFIG_UPDATE from cloud — update MQTT settings and reload bridge."""
        log.info("RegistrationService CONFIG_UPDATE received", keys=list(payload.keys()))

        # Fields that map to NodeSettings
        settings_fields = {
            "spb_mqtt_host", "spb_mqtt_port", "spb_mqtt_auth_strategy",
            "spb_mqtt_username", "spb_mqtt_password",
            "spb_mqtt_tls_ca_cert", "spb_mqtt_tls_client_cert", "spb_mqtt_tls_client_key",
            "zmq_proxy_host", "zmq_proxy_port",
            "unit_id", "registration_state", "spb_node_id",
        }
        update_data = {k: v for k, v in payload.items() if k in settings_fields}

        if update_data:
            try:
                resp = httpx.patch(f"{self._core_url}/api/v1/settings",
                                   json=update_data, timeout=10)
                log.info("CONFIG_UPDATE applied to NodeSettings", status=resp.status_code)
            except Exception as e:
                log.warning("CONFIG_UPDATE: could not reach core", error=str(e))

        # If MQTT settings changed, reload the bridge
        mqtt_keys = {"spb_mqtt_host", "spb_mqtt_port", "spb_mqtt_auth_strategy",
                     "spb_mqtt_username", "spb_mqtt_password",
                     "spb_mqtt_tls_ca_cert", "spb_mqtt_tls_client_cert", "spb_mqtt_tls_client_key"}
        if any(k in payload for k in mqtt_keys):
            try:
                resp = httpx.post(f"{self._bridge_url}/api/v1/settings/reload", timeout=10)
                log.info("CONFIG_UPDATE: bridge settings reload triggered", status=resp.status_code)
            except Exception as e:
                log.warning("CONFIG_UPDATE: could not reach bridge", error=str(e))

        # Update registration state if provided
        new_state = payload.get("registration_state")
        if new_state:
            self._state = new_state
            log.info("RegistrationService state updated", state=self._state)
