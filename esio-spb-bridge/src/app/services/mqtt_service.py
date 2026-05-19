"""
MQTTService — manages paho-mqtt connection to cloud broker and drains PendingStore.

State: connected / disconnected (no DRAINING/LIVE distinction).
On connect: fetch NBIRTH from esio-edge-core, publish immediately, then drain PendingStore FIFO.
On DCMD/NCMD: parse and forward to esio-edge-core processor/write.
"""
import threading
import time
from typing import Optional, Callable

import httpx
import paho.mqtt.client as mqtt

from app.core.db.pending_store import PendingStore
from app.core.spb.spb_builder import SpBBuilder
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class MQTTService:
    def __init__(
        self,
        store: PendingStore,
        builder: SpBBuilder,
        core_url: str,
        mqtt_host: str,
        mqtt_port: int,
        auth_strategy: str = "none",
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self._store = store
        self._builder = builder
        self._core_url = core_url
        self._mqtt_host = mqtt_host
        self._mqtt_port = mqtt_port
        self._auth_strategy = auth_strategy
        self._username = username
        self._password = password

        self._client: Optional[mqtt.Client] = None
        self._connected = False
        self._drain_lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        self._client = mqtt.Client(client_id=f"esio-spb-bridge-{id(self)}", clean_session=True)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

        if self._auth_strategy == "username_password" and self._username:
            self._client.username_pw_set(self._username, self._password)

        # Set NDEATH as last will
        ndeath_topic, ndeath_payload = self._builder.ndeath()
        self._client.will_set(ndeath_topic, ndeath_payload, qos=1, retain=False)

        self._client.connect_async(self._mqtt_host, self._mqtt_port, keepalive=60)
        self._client.loop_start()
        log.info("MQTTService started", host=self._mqtt_host, port=self._mqtt_port)

    def stop(self) -> None:
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
        self._connected = False
        log.info("MQTTService stopped")

    def reconnect_with_settings(
        self, host: str, port: int, auth_strategy: str,
        username: Optional[str], password: Optional[str]
    ) -> None:
        self.stop()
        self._mqtt_host = host
        self._mqtt_port = port
        self._auth_strategy = auth_strategy
        self._username = username
        self._password = password
        self.start()
        log.info("MQTTService reconnected", host=host, port=port)

    def _on_connect(self, client, userdata, flags, rc) -> None:
        if rc != 0:
            log.error("MQTTService connect failed", rc=rc)
            return
        self._connected = True
        log.info("MQTTService connected", host=self._mqtt_host, port=self._mqtt_port)

        # Subscribe to NCMD and DCMD
        ncmd_topic = self._builder.ncmd_topic()
        dcmd_prefix = self._builder.dcmd_topic_prefix() + "#"
        client.subscribe(ncmd_topic, qos=1)
        client.subscribe(dcmd_prefix, qos=1)
        log.info("Subscribed", ncmd=ncmd_topic, dcmd=dcmd_prefix)

        # Fetch and publish NBIRTH first, then drain queue
        threading.Thread(target=self._on_connect_sequence, daemon=True).start()

    def _on_connect_sequence(self) -> None:
        try:
            resp = httpx.get(f"{self._core_url}/api/v1/birth/node", timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                sources = data.get("sources", [])
                from app.core.spb.spb_builder import _build_metrics
                from esio_spb_builder import NBirthPacket, MetricDefinition, MetricDataType
                all_metrics = []
                for source in sources:
                    all_metrics.extend(_build_metrics(source.get("tags", [])))
                if not all_metrics:
                    all_metrics = [MetricDefinition(name="Node Control/Rebirth", alias=0,
                                                    data_type=MetricDataType.Boolean, value=False)]
                packet = NBirthPacket(group=self._builder.group_id,
                                      node=self._builder.node_id, metrics=all_metrics)
                self._client.publish(packet.topic, packet.serialize(), qos=1)
                log.info("NBIRTH published on connect")
        except Exception as e:
            log.warning("NBIRTH fetch failed on connect", error=str(e))

        self._drain()

    def _on_disconnect(self, client, userdata, rc) -> None:
        self._connected = False
        log.warning("MQTTService disconnected", rc=rc)

    def _on_message(self, client, userdata, msg) -> None:
        topic = msg.topic
        payload = msg.payload
        log.info("MQTTService received", topic=topic)

        dcmd_prefix = self._builder.dcmd_topic_prefix()
        try:
            metrics = self._builder.parse_cmd(payload)
        except Exception as e:
            log.warning("Failed to parse CMD payload", error=str(e))
            return

        if topic.startswith(dcmd_prefix):
            device_name = topic[len(dcmd_prefix):]
            self._forward_write(device_name, metrics)
        elif topic == self._builder.ncmd_topic():
            rebirth = any(m.get("name") == "Node Control/Rebirth" and m.get("value") for m in metrics)
            if rebirth:
                log.info("REBIRTH requested")
                threading.Thread(target=self._on_connect_sequence, daemon=True).start()

    def _forward_write(self, source_name: str, metrics: list) -> None:
        tags = [{"name": m["name"], "value": m["value"], "source": source_name} for m in metrics]
        try:
            resp = httpx.post(
                f"{self._core_url}/api/v1/processor/write",
                json={"tags": tags},
                timeout=10,
            )
            if resp.status_code != 200:
                log.warning("processor/write failed", status=resp.status_code, source=source_name)
        except Exception as e:
            log.warning("processor/write unreachable", error=str(e), source=source_name)

    def _drain(self) -> None:
        if not self._connected:
            return
        with self._drain_lock:
            batch = self._store.peek_batch(limit=50)
            for msg in batch:
                if not self._connected:
                    break
                result = self._client.publish(msg.topic, msg.payload, qos=1)
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    result.wait_for_publish(timeout=5.0)
                    self._store.delete(msg.id)
                    log.debug("PendingMessage delivered", seq=msg.sequence, type=msg.msg_type)
                else:
                    self._store.increment_attempts(msg.id)
                    log.warning("Publish failed", seq=msg.sequence, rc=result.rc)

    def trigger_drain(self) -> None:
        if self._connected:
            threading.Thread(target=self._drain, daemon=True).start()
