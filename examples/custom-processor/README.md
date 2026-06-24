# Custom Processor Guide

A processor is the adapter between `esio-edge-core` and a field device protocol. This guide explains the two patterns used in the codebase and walks through a complete implementation of each.

---

## How processors fit in

```
APScheduler (scan_rate)
      │
      ▼
ProcessorService._on_scan_requested()
      │  asyncio.to_thread(processor.read, tags)
      ▼
YourProcessor.read(tags)          ← YOUR CODE
      │  populates tag["measurements"]
      ▼
EventBus → DATA_COLLECTED
      │
      ▼
HistorianService → DuckDB
ReportService → esio-spb-bridge → SparkPlug B DDATA
```

`read()` is called in a thread (via `asyncio.to_thread`) so **blocking I/O is fine**. You do not need to use `asyncio` inside a processor.

---

## The `Processor` interface

Every processor implements this ABC from `app.core.drivers.processors.processor`:

```python
class Processor(ABC):

    def open(self, parameters: dict) -> None:
        """Called once when the channel starts. Store connection parameters and
        open the connection here. Raise on failure — the scheduler will not
        scan this channel if open() raises."""

    def close(self) -> None:
        """Tear down the connection. Called when the channel is removed or
        the service is stopping."""

    def shutdown(self) -> None:
        """Final cleanup after close(). Called once during service stop."""

    def read(self, tags: list) -> list:
        """Pull current values from the device (or drain the buffer).
        See the measurement format below. Returns the modified tags list."""

    def write(self, tags: list) -> list:
        """Push values to the device. Handles DCMD writes from the cloud.
        Returns tags with 'errors' populated."""

    def control(self, parameters: dict) -> dict:
        """Runtime reconfiguration without restart (e.g., change scan address).
        Returns a dict describing the new state."""
```

---

## Measurement format

`read()` must populate `tag["measurements"]` and `tag["errors"]` for every tag it processes.

```python
tag["errors"] = []           # list of error strings; empty = success
tag["measurements"] = [
    {
        "raw":       value,          # value as received from the device
        "cooked":    scaled_value,   # after any scaling/conversion (often same as raw)
        "collected": int(time.time() * 1000),  # Unix milliseconds — always wall clock
        "quality":   1.0,            # 0.0 (bad) to 1.0 (good)
        "text":      None,           # optional string label (e.g. "RUNNING", "FAULT")
    }
]
```

A pull processor typically returns one measurement per tag per scan. A push/buffer processor may return multiple measurements per tag (one per buffered value since the last scan), preserving the time order in which they arrived.

---

## Pattern A: Pull processor

A pull processor contacts the device **synchronously inside `read()`**. The scheduler calls `read()` at `scan_rate` intervals; your code opens a connection, reads the registers or API endpoint, and returns.

This is the right pattern for:
- Protocols with a request/response model: Modbus, BACnet, HTTP/REST APIs, SNMP, OPC-UA
- Devices that hold the current value until queried

### Example: HTTP REST pull processor

Reads tag values from a JSON REST endpoint. Each tag's `address` field is a URL path (e.g., `/sensors/temperature`).

```python
# esio-edge-core/src/app/core/drivers/processors/http_processor.py
"""
HTTPProcessor — reads tag values from a JSON REST API.

Channel parameters:
  base_url: str     — API base URL (e.g. "http://192.168.1.10:8080")
  timeout:  float   — request timeout in seconds (default: 5.0)
  username: str     — HTTP Basic Auth username (optional)
  password: str     — HTTP Basic Auth password (optional)

Tag parameters:
  address:  str     — URL path appended to base_url (e.g. "/sensors/temp")
  json_key: str     — key to extract from the JSON response (default: "value")
  type:     str     — "float" | "int" | "bool" | "string" (default: "float")
"""
import time
from typing import Optional

import requests
from requests.auth import HTTPBasicAuth

from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class HTTPProcessor(Processor):

    def __init__(self):
        self._base_url: str = ""
        self._timeout: float = 5.0
        self._auth: Optional[HTTPBasicAuth] = None
        self._session: Optional[requests.Session] = None

    def open(self, parameters: dict) -> None:
        self._base_url = parameters.get("base_url", "").rstrip("/")
        self._timeout  = float(parameters.get("timeout", 5.0))

        username = parameters.get("username")
        password = parameters.get("password")
        self._auth = HTTPBasicAuth(username, password) if username else None

        self._session = requests.Session()
        if self._auth:
            self._session.auth = self._auth

        # Verify the base URL is reachable
        try:
            self._session.get(self._base_url + "/", timeout=self._timeout)
        except requests.RequestException as e:
            raise ConnectionError(f"Cannot reach {self._base_url}: {e}") from e

        log.info("HTTPProcessor opened", base_url=self._base_url)

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None
        log.info("HTTPProcessor closed")

    def shutdown(self) -> None:
        self.close()

    def read(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)

        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            address  = tag.get("address", "")
            json_key = tag.get("parameters", {}).get("json_key", "value")
            tag_type = (tag.get("type") or "float").lower()

            url = f"{self._base_url}/{address.lstrip('/')}"
            try:
                resp = self._session.get(url, timeout=self._timeout)
                resp.raise_for_status()
                data = resp.json()
            except requests.Timeout:
                tag["errors"].append(f"Timeout reading {url}")
                continue
            except requests.HTTPError as e:
                tag["errors"].append(f"HTTP {resp.status_code} from {url}")
                continue
            except Exception as e:
                tag["errors"].append(f"Read failed: {e}")
                continue

            raw = data.get(json_key)
            if raw is None:
                tag["errors"].append(f"Key {json_key!r} not in response: {data}")
                continue

            cooked = _coerce(raw, tag_type)
            tag["measurements"].append({
                "raw":       raw,
                "cooked":    cooked,
                "collected": now_ms,
                "quality":   1.0,
                "text":      None,
            })

        return tags

    def write(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)

        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            address  = tag.get("address", "")
            json_key = tag.get("parameters", {}).get("json_key", "value")
            value    = tag.get("value")

            url = f"{self._base_url}/{address.lstrip('/')}"
            try:
                resp = self._session.post(url, json={json_key: value},
                                          timeout=self._timeout)
                resp.raise_for_status()
                tag["measurements"].append({
                    "raw": value, "cooked": value,
                    "collected": now_ms, "quality": 1.0,
                })
            except Exception as e:
                tag["errors"].append(str(e))

        return tags

    def control(self, parameters: dict) -> dict:
        if "base_url" in parameters:
            self.close()
            self.open(parameters)
        return {"base_url": self._base_url, "timeout": self._timeout}


def _coerce(raw, tag_type: str):
    """Convert a raw JSON value to the expected Python type."""
    try:
        if tag_type in ("bool", "boolean"):
            return bool(raw) if not isinstance(raw, str) else raw.lower() in ("true", "1", "yes")
        if tag_type in ("int", "16int", "32int"):
            return int(float(raw))
        if tag_type == "string":
            return str(raw)
        return float(raw)
    except (ValueError, TypeError):
        return raw
```

---

## Pattern B: Push / buffer processor

A push processor has a **background thread that receives data** (from MQTT, WebSocket, serial, UDP, etc.) and stores it in an in-memory buffer. When the scheduler calls `read()`, the buffer is **drained** and all buffered values are returned as measurements.

This preserves every data point that arrived between scans — important for high-frequency sensors where you do not want to downsample by only keeping the value at scan time.

This is the right pattern for:
- Protocols where the device initiates transmission: MQTT, WebSocket, OPC-UA subscriptions, UDP datagrams, serial streams
- High-frequency sensors where values arrive faster than the scan rate

### Example: WebSocket push processor

A background thread connects to a WebSocket endpoint and buffers every JSON message it receives. `read()` drains the buffer and returns all measurements since the last scan.

```python
# esio-edge-core/src/app/core/drivers/processors/websocket_processor.py
"""
WebSocketProcessor — buffers values pushed over a WebSocket connection.

The background listener thread connects on open() and remains connected
until close(). Values arrive as JSON: {"tag": "temperature", "value": 72.4}.
read() drains the buffer for each tag and returns all buffered measurements.

Channel parameters:
  url:     str  — WebSocket URL (e.g. "ws://192.168.1.10:9000/stream")
  maxlen:  int  — max buffered values per tag address (default: 300)
  timeout: int  — reconnect wait seconds on disconnect (default: 5)

Tag parameters:
  address: str  — value of the "tag" field in the WebSocket JSON messages
  type:    str  — "float" | "int" | "bool" | "string" (default: "float")
"""
import collections
import json
import threading
import time
from typing import Optional

import websocket   # pip install websocket-client

from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


class _WebSocketListener(threading.Thread):
    """Daemon thread that maintains a WebSocket connection and buffers values."""

    def __init__(self, url: str, maxlen: int, reconnect_wait: int,
                 on_value):
        super().__init__(daemon=True, name="ws-listener")
        self._url            = url
        self._maxlen         = maxlen
        self._reconnect_wait = reconnect_wait
        self._on_value       = on_value   # callable(address, value, timestamp_ms)
        self._running        = False
        self._ws: Optional[websocket.WebSocketApp] = None

    def run(self) -> None:
        self._running = True
        while self._running:
            try:
                self._ws = websocket.WebSocketApp(
                    self._url,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
                self._ws.run_forever()
            except Exception as e:
                log.warning("WebSocketListener error", error=str(e))

            if self._running:
                log.info("WebSocketListener reconnecting",
                         wait=self._reconnect_wait)
                time.sleep(self._reconnect_wait)

    def _on_message(self, ws, raw: str) -> None:
        received_ms = int(time.time() * 1000)
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            log.debug("WebSocketListener non-JSON message", raw=raw[:100])
            return

        address = msg.get("tag") or msg.get("address")
        value   = msg.get("value")
        # Prefer a timestamp embedded in the message; fall back to wall clock.
        ts_ms   = msg.get("timestamp_ms", received_ms)

        if address is None or value is None:
            log.debug("WebSocketListener message missing tag/value", msg=msg)
            return

        self._on_value(address=str(address), value=value, timestamp_ms=ts_ms)

    def _on_error(self, ws, error) -> None:
        log.warning("WebSocketListener error", error=str(error))

    def _on_close(self, ws, close_status_code, close_msg) -> None:
        log.info("WebSocketListener closed", code=close_status_code)

    def shutdown(self) -> None:
        self._running = False
        if self._ws:
            self._ws.close()


class WebSocketProcessor(Processor):
    """
    Buffers values pushed from a WebSocket stream; drains buffer on read().

    Each message must be JSON with "tag" and "value" keys:
      {"tag": "temperature", "value": 72.4}
      {"tag": "pressure",    "value": 14.7, "timestamp_ms": 1718000000000}

    The "tag" field maps to the tag's "address" in esio-edge-core.
    """

    def __init__(self):
        self._lock       = threading.Lock()
        self._buffers:  dict[str, collections.deque] = {}
        self._listener: Optional[_WebSocketListener] = None
        self._maxlen     = 300

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def open(self, parameters: dict) -> None:
        url             = parameters.get("url", "")
        self._maxlen    = int(parameters.get("maxlen", 300))
        reconnect_wait  = int(parameters.get("timeout", 5))

        if not url:
            raise ValueError("WebSocketProcessor requires a 'url' channel parameter")

        self._buffers = {}
        self._listener = _WebSocketListener(
            url=url,
            maxlen=self._maxlen,
            reconnect_wait=reconnect_wait,
            on_value=self._buffer_value,
        )
        self._listener.start()
        log.info("WebSocketProcessor opened", url=url, maxlen=self._maxlen)

    def close(self) -> None:
        if self._listener:
            self._listener.shutdown()
            self._listener = None
        log.info("WebSocketProcessor closed")

    def shutdown(self) -> None:
        self.close()

    # ── Buffer management ─────────────────────────────────────────────────────

    def _buffer_value(self, address: str, value, timestamp_ms: int) -> None:
        """Called from the listener thread — must hold the lock."""
        with self._lock:
            if address not in self._buffers:
                self._buffers[address] = collections.deque(maxlen=self._maxlen)
            self._buffers[address].append((value, timestamp_ms))
        log.debug("WebSocketProcessor buffered", address=address, value=value)

    # ── read() — drains the buffer for each tag ───────────────────────────────

    def read(self, tags: list) -> list:
        """
        Drain buffered values for every tag and return them as measurements.

        Returns one measurement per buffered value, preserving arrival order.
        If no values arrived since the last scan, measurements is empty — the
        historian treats this as "no new data" and does not write a row.
        """
        for tag in tags:
            tag["errors"]       = []
            tag["measurements"] = []

            address  = tag.get("address", "")
            tag_type = (tag.get("type") or "float").lower()

            # Swap out the buffer under the lock, then process without holding it.
            with self._lock:
                buffered = list(self._buffers.pop(address, collections.deque()))

            for raw_value, ts_ms in buffered:
                cooked = _coerce(raw_value, tag_type)
                tag["measurements"].append({
                    "raw":       raw_value,
                    "cooked":    cooked,
                    "collected": ts_ms,   # original arrival timestamp
                    "quality":   1.0,
                    "text":      None,
                })

        return tags

    # ── write() — publish a value back to the WebSocket server ────────────────

    def write(self, tags: list) -> list:
        """
        Push a value back over the WebSocket connection as a JSON message:
          {"tag": "setpoint", "value": 68.0}
        """
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"]       = []
            tag["measurements"] = []

            address = tag.get("address", "")
            value   = tag.get("value")

            if self._listener and self._listener._ws:
                try:
                    msg = json.dumps({"tag": address, "value": value})
                    self._listener._ws.send(msg)
                    tag["measurements"].append({
                        "raw": value, "cooked": value,
                        "collected": now_ms, "quality": 1.0,
                    })
                except Exception as e:
                    tag["errors"].append(f"WebSocket send failed: {e}")
            else:
                tag["errors"].append("WebSocket not connected")

        return tags

    def control(self, parameters: dict) -> dict:
        if "url" in parameters:
            self.close()
            self.open(parameters)
        return {"connected": self._listener is not None}


def _coerce(raw, tag_type: str):
    """Convert a buffered value to the expected Python type."""
    try:
        if tag_type in ("bool", "boolean"):
            return bool(raw) if not isinstance(raw, str) else raw.lower() in ("true", "1")
        if tag_type in ("int", "16int", "32int"):
            return int(float(raw))
        if tag_type == "string":
            return str(raw)
        return float(raw)
    except (ValueError, TypeError):
        return raw
```

---

## Registering your processor

Add your new type to the factory in `esio-edge-core/src/app/api.py`:

```python
from app.core.drivers.processors.http_processor      import HTTPProcessor
from app.core.drivers.processors.websocket_processor import WebSocketProcessor

# Inside the lifespan startup block, after the existing registrations:
processor_factory.register("http",      lambda params: HTTPProcessor())
processor_factory.register("websocket", lambda params: WebSocketProcessor())
```

That's the entire registration step. The type name (`"http"`, `"websocket"`) is what you use in the `type` field when defining a driver via the CLI.

---

## Configuring your processor via the CLI

```bash
./bin/prompt.sh
```

### Pull processor (HTTP example)

```
# Define a driver (connection settings)
> config driver define
  name: rest-gateway
  type: http
  base_url: http://192.168.1.50:8080
  timeout: 5.0

# Create a channel (links driver → scan schedule)
> config channel define
  name: rest-channel
  driver: rest-gateway
  scan_rate: 10       # call read() every 10 seconds
  report_rate: 10     # publish SpB DDATA every 10 seconds

# Define a source (a logical device on the channel)
> config source define
  name: FLOW_METER_01
  channel: rest-channel

# Add tags — each address is a URL path relative to base_url
> config tag define --source FLOW_METER_01
  name: FlowRate
  address: /api/flow/rate
  type: float

> config tag define --source FLOW_METER_01
  name: TotalVolume
  address: /api/flow/total
  type: float
```

At the next scan interval, `ProcessorService` calls `HTTPProcessor.read()` with both tags, fetches `GET http://192.168.1.50:8080/api/flow/rate` and `GET http://192.168.1.50:8080/api/flow/total`, and publishes the results as a `DDATA` message.

### Push processor (WebSocket example)

```
> config driver define
  name: ws-stream
  type: websocket
  url: ws://192.168.1.50:9000/stream
  maxlen: 600         # buffer up to 600 values per tag between scans
  timeout: 5          # reconnect wait seconds

> config channel define
  name: ws-channel
  driver: ws-stream
  scan_rate: 5        # drain buffer every 5 seconds
  report_rate: 5

> config source define
  name: VIBRATION_SENSOR_01
  channel: ws-channel

> config tag define --source VIBRATION_SENSOR_01
  name: VibrationX
  address: vib_x      # matches "tag" field in WebSocket JSON messages
  type: float

> config tag define --source VIBRATION_SENSOR_01
  name: VibrationY
  address: vib_y
  type: float
```

The background `_WebSocketListener` thread connects immediately and buffers every `{"tag": "vib_x", "value": 0.023}` message it receives. Every 5 seconds, `read()` drains the buffer and returns all values as individual measurements — the historian writes a row for each one, preserving the full time series even if the sensor publishes at 20 Hz.

---

## Key differences between the two patterns

| | Pull | Push / buffer |
|---|---|---|
| Who initiates data transfer | Your `read()` code | The device / external system |
| Data during scan interval | Not collected | Buffered and returned in bulk |
| Timestamp accuracy | Wall clock at scan time | Can be device-provided timestamp |
| Good for | Request/response protocols | Streaming / event-driven protocols |
| Threading | `read()` blocks — that's fine | Background thread + lock required |
| Measurements per tag per scan | Exactly 1 | 0 to N (one per buffered value) |

---

## Testing your processor

Add a unit test in `esio-edge-core/tests/drivers/` that mocks the external connection:

```python
# tests/drivers/test_http_processor.py
from unittest.mock import patch, MagicMock
from app.core.drivers.processors.http_processor import HTTPProcessor

def test_read_returns_measurement():
    proc = HTTPProcessor()

    mock_resp = MagicMock()
    mock_resp.json.return_value = {"value": 72.4}
    mock_resp.raise_for_status = lambda: None

    with patch("requests.Session.get", return_value=mock_resp):
        proc.open({"base_url": "http://test.local"})
        tags = [{"name": "Temp", "address": "/temp", "type": "float",
                 "parameters": {}, "errors": [], "measurements": []}]
        result = proc.read(tags)

    assert result[0]["measurements"][0]["cooked"] == 72.4
    assert result[0]["measurements"][0]["quality"] == 1.0
    assert result[0]["errors"] == []
```

```python
# tests/drivers/test_websocket_processor.py
import time
from app.core.drivers.processors.websocket_processor import WebSocketProcessor

def test_read_drains_buffer():
    proc = WebSocketProcessor()
    proc._maxlen = 300
    proc._buffers = {}

    # Simulate three messages arriving before the scan
    proc._buffer_value("vib_x", 0.011, int(time.time() * 1000) - 2000)
    proc._buffer_value("vib_x", 0.014, int(time.time() * 1000) - 1000)
    proc._buffer_value("vib_x", 0.009, int(time.time() * 1000))

    tags = [{"name": "VibrationX", "address": "vib_x", "type": "float",
             "parameters": {}, "errors": [], "measurements": []}]
    result = proc.read(tags)

    assert len(result[0]["measurements"]) == 3
    assert result[0]["errors"] == []
    # Buffer is drained — next read() returns empty
    result2 = proc.read(tags)
    assert len(result2[0]["measurements"]) == 0
```

---

## Adding a `pyproject.toml` dependency

If your processor uses a third-party library, add it to `esio-edge-core/pyproject.toml`:

```toml
[project]
dependencies = [
    # ... existing deps ...
    "requests>=2.31",       # for HTTPProcessor
    "websocket-client>=1.8",  # for WebSocketProcessor
]
```

Then rebuild the Docker image:

```bash
docker compose build esio-edge-core
docker compose up -d esio-edge-core
```
