"""
BACnetProcessor — reads and writes BACnet objects via BACpypes3.

BACpypes3 is async-native. This processor bridges it with the synchronous
Processor interface by running a dedicated asyncio event loop in a background
daemon thread. All BACnet I/O is scheduled on that loop via
asyncio.run_coroutine_threadsafe().

Tag address format:
  "<object_type>:<instance>"             — reads/writes presentValue
  "<object_type>:<instance>:<property>"  — reads/writes named property

  Examples:
    "analogInput:1"                       → analog-input 1, presentValue
    "analogInput:1:presentValue"          → same explicit form
    "binaryOutput:2:presentValue"         → binary-output 2, presentValue
    "analogValue:5:relinquishDefault"     → analog-value 5, relinquishDefault

Channel parameters (in channel.parameters):
  device_address:   str   IP address of the target BACnet/IP device
                          (container name works in Docker bridge network)
                          default: "127.0.0.1"
  device_id:        int   BACnet device instance number of the target
                          default: 1001
  local_address:    str   Local IP for BACpypes3 app ("0.0.0.0" = all interfaces)
                          default: "0.0.0.0"
  local_device_id:  int   Our own BACnet device instance number
                          default: 599
  local_device_name:str   Our BACnet device name
                          default: "esio-edge-core"
  read_timeout:     float Seconds to wait for a read response
                          default: 10.0
  write_priority:   int   BACnet write priority (1-16, 8=manual operator)
                          default: 8
"""
import asyncio
import threading
import time
from typing import Optional, Any

from bacpypes3.ipv4.app import NormalApplication
from bacpypes3.local.device import DeviceObject
from bacpypes3.pdu import Address

from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)

DEFAULT_PROPERTY = "presentValue"


def _parse_address(address: str) -> tuple[str, str]:
    """
    Parse tag address into (object_identifier, property_identifier).

    "analogInput:1"               → ("analogInput:1", "presentValue")
    "analogInput:1:presentValue"  → ("analogInput:1", "presentValue")
    "binaryOutput:2:relinquishDefault" → ("binaryOutput:2", "relinquishDefault")
    """
    parts = address.strip().split(":")
    if len(parts) >= 3:
        # Last segment is the property; first two are object type and instance
        obj_type = parts[0]
        instance = parts[1]
        prop = parts[2]
        return f"{obj_type}:{instance}", prop
    elif len(parts) == 2:
        return address, DEFAULT_PROPERTY
    else:
        raise ValueError(
            f"Invalid BACnet address: {address!r}. "
            "Expected '<type>:<instance>' or '<type>:<instance>:<property>'"
        )


def _to_float(value: Any) -> Any:
    """Convert BACnet value to Python scalar for historian storage."""
    try:
        if hasattr(value, "value"):
            return float(value.value)
        return float(value)
    except (TypeError, ValueError):
        return str(value)


class BACnetProcessor(Processor):
    """
    BACnet/IP processor using BACpypes3.

    open() starts a dedicated asyncio event loop in a daemon thread and
    initialises the BACpypes3 NormalApplication. close() tears it all down.
    read() and write() are synchronous wrappers that schedule coroutines on
    the background loop and block until they complete.
    """

    def __init__(self):
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._app: Optional[NormalApplication] = None
        self._device_address: str = "127.0.0.1"
        self._read_timeout: float = 10.0
        self._write_priority: int = 8
        self._opened: bool = False
        self._parameters: dict = {}

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def open(self, parameters: dict) -> None:
        self._parameters = parameters or {}
        self._device_address = str(self._parameters.get("device_address", "127.0.0.1"))
        self._read_timeout = float(self._parameters.get("read_timeout", 10.0))
        self._write_priority = int(self._parameters.get("write_priority", 8))

        # Start background asyncio event loop
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._loop.run_forever, daemon=True, name="bacnet-loop"
        )
        self._thread.start()

        # Initialise BACpypes3 app inside the background loop
        self._run_async(self._async_open(), timeout=15)
        self._opened = True
        log.info("BACnetProcessor opened", device_address=self._device_address)

    def close(self) -> None:
        if self._opened and self._app:
            try:
                self._run_async(self._async_close(), timeout=5)
            except Exception as e:
                log.warning("BACnetProcessor close error", error=str(e))
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=5)
        self._app = None
        self._opened = False
        log.info("BACnetProcessor closed")

    def shutdown(self) -> None:
        self.close()
        log.info("BACnetProcessor shutdown")

    # ── Read ──────────────────────────────────────────────────────────────────

    def read(self, tags: list) -> list:
        return self._run_async(self._async_read(tags), timeout=self._read_timeout + 5)

    async def _async_read(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_writeonly") or tag.get("isWriteonly"):
                tag["errors"].append(f'{tag["name"]} is write-only')
                tag["measurements"].append({"collected": now_ms, "quality": 0.0})
                continue

            try:
                obj_id, prop = _parse_address(tag.get("address", ""))
                value = await asyncio.wait_for(
                    self._app.read_property(self._device_address, obj_id, prop),
                    timeout=self._read_timeout,
                )
                cooked = _to_float(value)
                tag["measurements"].append({
                    "raw": cooked,
                    "cooked": cooked,
                    "collected": now_ms,
                    "quality": 1.0,
                    "text": str(value) if not isinstance(value, (int, float)) else None,
                })
            except asyncio.TimeoutError:
                tag["errors"].append(f"BACnet read timeout for {tag.get('address')}")
            except Exception as e:
                log.warning("BACnet read error", tag=tag.get("name"), error=str(e))
                tag["errors"].append(str(e))

        return tags

    # ── Write ─────────────────────────────────────────────────────────────────

    def write(self, tags: list) -> list:
        return self._run_async(self._async_write(tags), timeout=self._read_timeout + 5)

    async def _async_write(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_readonly") or tag.get("isReadonly"):
                tag["errors"].append(f'{tag["name"]} is read-only')
                continue

            try:
                obj_id, prop = _parse_address(tag.get("address", ""))
                raw_value = tag.get("value")
                typed_value = self._coerce(raw_value, tag.get("type"))

                await asyncio.wait_for(
                    self._app.write_property(
                        self._device_address, obj_id, prop,
                        typed_value, priority=self._write_priority,
                    ),
                    timeout=self._read_timeout,
                )
                tag["measurements"].append({
                    "raw": typed_value,
                    "cooked": typed_value,
                    "collected": now_ms,
                    "quality": 1.0,
                    "text": None,
                })
            except asyncio.TimeoutError:
                tag["errors"].append(f"BACnet write timeout for {tag.get('address')}")
            except Exception as e:
                log.warning("BACnet write error", tag=tag.get("name"), error=str(e))
                tag["errors"].append(str(e))

        return tags

    # ── Control ───────────────────────────────────────────────────────────────

    def control(self, parameters: dict) -> dict:
        """
        Supported control commands:
          {"action": "who_is"}                         — broadcast who-is
          {"action": "who_is", "device_id": 1001}      — targeted who-is
          {"action": "reconnect", "device_address": "x"} — change target
        """
        action = parameters.get("action", "who_is")
        if action == "who_is":
            # who_is() internally calls request() which requires a running event loop.
            # Schedule it on the background loop via a wrapper coroutine.
            device_id = parameters.get("device_id")

            async def _do_who_is():
                if device_id:
                    self._app.who_is(
                        low_limit=int(device_id),
                        high_limit=int(device_id),
                        address=self._device_address,
                    )
                else:
                    self._app.who_is()

            try:
                self._run_async(_do_who_is(), timeout=5)
            except Exception as e:
                log.warning("who_is error", error=str(e))
            return {"action": "who_is", "status": "sent"}

        if action == "reconnect":
            new_addr = parameters.get("device_address")
            if new_addr:
                self._device_address = str(new_addr)
            return {"action": "reconnect", "device_address": self._device_address}

        return {"error": f"Unknown control action: {action}"}

    # ── Internal helpers ──────────────────────────────────────────────────────

    async def _async_open(self) -> None:
        p = self._parameters
        device = DeviceObject(
            objectIdentifier=f"device:{p.get('local_device_id', 599)}",
            objectName=str(p.get("local_device_name", "esio-edge-core")),
            vendorIdentifier=999,
        )
        local_addr = str(p.get("local_address", "0.0.0.0"))
        self._app = NormalApplication(device, Address(local_addr))

    async def _async_close(self) -> None:
        if self._app:
            self._app.close()

    def _run_async(self, coro, timeout: float = 30.0):
        """Schedule a coroutine on the background loop and block for result."""
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=timeout)

    @staticmethod
    def _coerce(value: Any, tag_type: Optional[str]) -> Any:
        """Convert tag value to appropriate Python type for BACnet write."""
        t = (tag_type or "").lower()
        try:
            if t in ("bool", "boolean"):
                if isinstance(value, str):
                    return value.lower() in ("true", "1", "yes", "on")
                return bool(value)
            if t in ("16int", "32int", "64int", "8int"):
                return int(float(value))
            return float(value)
        except (TypeError, ValueError):
            return value
