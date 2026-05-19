"""
IoT MQTT processor for esio-edge-core.

Subscribes to a local MQTT broker (e.g., Mosquitto in docker-compose).
Buffers incoming values in a deque per address topic.
read() drains the buffer — identical pattern to es-gateway's IoTProcessor.

Uses paho-mqtt 2.x API (CallbackAPIVersion required in 2.0+).

Channel parameters:
  host: str      — MQTT broker host (default: 'localhost')
  port: int      — MQTT broker port (default: 1883)
  prefix: str    — topic prefix to subscribe to (default: 'sensors')
  maxlen: int    — max buffered values per address (default: 300)
  delay: float   — reconnect delay (default: 1.0)
"""
import copy
import json
import time
import threading
import collections
from typing import Optional

import paho.mqtt.client as mqtt

from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class IoTListener(threading.Thread):
    """Daemon thread that subscribes to MQTT and buffers incoming values."""

    def __init__(self, host: str, port: int, prefix: str, maxlen: int,
                 on_value: callable):
        super().__init__(daemon=True, name="iot-listener")
        self._host = host
        self._port = port
        self._prefix = prefix.rstrip("/")
        self._maxlen = maxlen
        self._on_value = on_value
        self._client: Optional[mqtt.Client] = None
        self._running = False

    def run(self) -> None:
        self._running = True
        # paho-mqtt 2.x requires CallbackAPIVersion
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"esio-iot-{id(self)}",
        )
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect

        try:
            self._client.connect(self._host, self._port, keepalive=60)
            self._client.loop_forever()
        except Exception as e:
            log.warning("IoTListener connection failed", host=self._host, error=str(e))

    def _on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        topic = f"{self._prefix}/#"
        client.subscribe(topic, qos=0)
        log.info("IoTListener connected and subscribed", topic=topic,
                 host=self._host, port=self._port)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties) -> None:
        if self._running:
            log.warning("IoTListener disconnected", reason_code=reason_code)

    def _on_message(self, client, userdata, msg) -> None:
        topic = msg.topic
        payload = msg.payload
        try:
            value = payload.decode("utf-8") if payload else None
        except Exception:
            value = None

        if not (topic and value):
            return

        # Strip the prefix to get the address
        prefix_with_slash = self._prefix + "/"
        if topic.startswith(prefix_with_slash):
            address = topic[len(prefix_with_slash):]
        elif topic == self._prefix:
            address = ""
        else:
            return

        if address:
            self._on_value(address=address, value=value)

    def shutdown(self) -> None:
        self._running = False
        if self._client:
            self._client.disconnect()
            self._client.loop_stop()


class SimpleIoTProcessor(Processor):
    """
    Subscribes to MQTT topics under a prefix.
    Each topic's last segment maps to a tag address.
    Buffer drains on read().
    """

    def __init__(self):
        self._parameters: dict = {}
        self._lock = threading.Lock()
        self._value_map: dict[str, collections.deque] = {}
        self._listener: Optional[IoTListener] = None
        self._host = "localhost"
        self._port = 1883
        self._prefix = "sensors"
        self._maxlen = 300

    def open(self, parameters: dict) -> None:
        self._parameters = copy.deepcopy(parameters) if parameters else {}
        self._host = self._parameters.get("host", "localhost")
        self._port = int(self._parameters.get("port", 1883))
        self._prefix = self._parameters.get("prefix", "sensors").rstrip("/")
        self._maxlen = int(self._parameters.get("maxlen", 300))
        self._value_map = {}

        self._listener = IoTListener(
            host=self._host,
            port=self._port,
            prefix=self._prefix,
            maxlen=self._maxlen,
            on_value=self._on_value_changed,
        )
        self._listener.start()
        log.info("SimpleIoTProcessor opened", host=self._host, port=self._port,
                 prefix=self._prefix)

    def close(self) -> None:
        if self._listener:
            self._listener.shutdown()
            self._listener = None
        log.info("SimpleIoTProcessor closed")

    def shutdown(self) -> None:
        self.close()

    def _on_value_changed(self, address: str, value: str) -> None:
        with self._lock:
            if address not in self._value_map:
                self._value_map[address] = collections.deque(maxlen=self._maxlen)
            self._value_map[address].append(value)
        log.debug("IoT value buffered", address=address, value=value)

    def _parse_value(self, value: str, tag_type: Optional[str]) -> any:
        t = (tag_type or "").lower()
        try:
            if t in ("bool", "boolean"):
                return value.lower() in ("true", "1", "yes", "on")
            if t in ("16int", "32int", "64int", "8int"):
                return int(float(value))
            if t in ("16uint", "32uint", "64uint", "8uint"):
                return abs(int(float(value)))
            return float(value)
        except (ValueError, TypeError):
            return value

    def read(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_writeonly") or tag.get("isWriteonly"):
                tag["errors"].append(f'{tag["name"]} is write-only')
                tag["measurements"].append({"collected": now_ms, "quality": 0.0})
                continue

            address = tag.get("address", "")
            with self._lock:
                if address in self._value_map:
                    values = list(self._value_map[address])
                    self._value_map[address] = collections.deque(maxlen=self._maxlen)
                else:
                    values = []

            for raw_value in values:
                cooked = self._parse_value(raw_value, tag.get("type"))
                tag["measurements"].append({
                    "raw": raw_value,
                    "cooked": cooked,
                    "collected": now_ms,
                    "quality": 1.0,
                    "text": None,
                })

        return tags

    def write(self, tags: list) -> list:
        import paho.mqtt.publish as publish
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_readonly") or tag.get("isReadonly"):
                tag["errors"].append(f'{tag["name"]} is read-only')
                continue

            address = tag.get("address", "")
            value = str(tag.get("value", ""))
            topic = f"{self._prefix}/{address}"

            try:
                publish.single(topic, value, hostname=self._host, port=self._port, qos=1)
                tag["measurements"].append({
                    "raw": value,
                    "cooked": value,
                    "collected": now_ms,
                    "quality": 1.0,
                })
            except Exception as e:
                log.warning("IoT publish failed", topic=topic, error=str(e))
                tag["errors"].append(str(e))

        return tags

    def control(self, parameters: dict) -> dict:
        if "prefix" in parameters:
            self._prefix = parameters["prefix"]
        return {"prefix": self._prefix, "host": self._host, "port": self._port}


class JSONIoTProcessor(SimpleIoTProcessor):
    """
    Variant that expects JSON payloads with a 'value' key.
    e.g. {"value": 72.4, "unit": "F"}
    """

    def _on_value_changed(self, address: str, value: str) -> None:
        try:
            packet = json.loads(value)
            extracted = str(packet["value"]) if "value" in packet else None
            if extracted is not None:
                with self._lock:
                    if address not in self._value_map:
                        self._value_map[address] = collections.deque(maxlen=self._maxlen)
                    self._value_map[address].append(extracted)
        except (ValueError, KeyError) as e:
            log.debug("JSONIoTProcessor parse error", address=address, error=str(e))
