"""
ModbusTCPProcessor and ModbusSerialProcessor for esio-edge-core.

Adapted from es-gateway using pymodbus 3.x API.
Key changes from 2.x:
  - BinaryPayloadDecoder/Builder replaced by convert_from/to_registers()
  - unit= kwarg replaced by device_id=
  - ModbusTcpClient/ModbusSerialClient now in pymodbus.client
  - Endian.Big replaced by word_order='big'/'little' string
  - ModbusSerialClient uses framer=FramerType.RTU instead of method=
"""
import time
import struct
import collections
from typing import Optional

from pymodbus.client import ModbusTcpClient, ModbusSerialClient
from pymodbus.framer import FramerType

from app.core.drivers.processors.processor import Processor
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# Map es-gateway type strings → (DATATYPE, register_count)
# register_count=0 means variable (string/bits)
_TYPE_MAP = {
    "32float":  (ModbusTcpClient.DATATYPE.FLOAT32,  2),
    "32float2": (ModbusTcpClient.DATATYPE.FLOAT32,  2),
    "float":    (ModbusTcpClient.DATATYPE.FLOAT32,  2),
    "64float":  (ModbusTcpClient.DATATYPE.FLOAT64,  4),
    "64float2": (ModbusTcpClient.DATATYPE.FLOAT64,  4),
    "16int":    (ModbusTcpClient.DATATYPE.INT16,    1),
    "16uint":   (ModbusTcpClient.DATATYPE.UINT16,   1),
    "8int":     (ModbusTcpClient.DATATYPE.INT16,    1),
    "8uint":    (ModbusTcpClient.DATATYPE.UINT16,   1),
    "32int":    (ModbusTcpClient.DATATYPE.INT32,    2),
    "32uint":   (ModbusTcpClient.DATATYPE.UINT32,   2),
    "64int":    (ModbusTcpClient.DATATYPE.INT64,    4),
    "64uint":   (ModbusTcpClient.DATATYPE.UINT64,   4),
    "bool":     (ModbusTcpClient.DATATYPE.UINT16,   1),
    "boolean":  (ModbusTcpClient.DATATYPE.UINT16,   1),
    "string":   (ModbusTcpClient.DATATYPE.STRING,   0),
    "bits":     (ModbusTcpClient.DATATYPE.BITS,     0),
    "ignore":   (ModbusTcpClient.DATATYPE.UINT16,   1),
}
_DEFAULT_TYPE = (ModbusTcpClient.DATATYPE.UINT16, 1)


def _get_type(type_str: Optional[str]) -> tuple:
    return _TYPE_MAP.get((type_str or "").lower(), _DEFAULT_TYPE)


def _coerce_write_value(value, data_type) -> float | int | str:
    """Coerce a string value to the correct Python type for convert_to_registers."""
    if data_type in (ModbusTcpClient.DATATYPE.FLOAT32, ModbusTcpClient.DATATYPE.FLOAT64):
        return float(value)
    if data_type == ModbusTcpClient.DATATYPE.STRING:
        return str(value)
    # All int types
    return int(float(value))


class ModbusProcessor(Processor):
    """Base class for Modbus processors. Subclasses provide the client."""

    def __init__(self):
        self._client: Optional[ModbusTcpClient | ModbusSerialClient] = None
        self._parameters: dict = {}
        self._device_id: int = 1
        self._word_order: str = "big"
        self._opened: bool = False

    def open(self, parameters: dict) -> None:
        self._parameters = parameters or {}
        self._device_id = int(self._parameters.get("unit", self._parameters.get("device_id", 1)))
        self._word_order = self._parameters.get("word_order", "big")
        self._client = self._create_client()
        connected = self._client.connect()
        if not connected:
            raise ConnectionError(
                f"Modbus connect failed to {self._parameters.get('host', self._parameters.get('port'))}"
            )
        self._opened = True
        log.info(f"{self.__class__.__name__} opened", device_id=self._device_id)

    def close(self) -> None:
        if self._client and self._opened:
            self._client.close()
            self._opened = False
            log.info(f"{self.__class__.__name__} closed")

    def shutdown(self) -> None:
        self.close()
        log.info(f"{self.__class__.__name__} shutdown")

    def read(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_writeonly") or tag.get("isWriteonly"):
                tag["errors"].append(f'{tag["name"]} is write-only')
                tag["measurements"].append({"collected": now_ms, "quality": 0.0})
                continue

            try:
                address = int(tag.get("address", 0))
                data_type, reg_count = _get_type(tag.get("type"))
                count = reg_count if reg_count > 0 else int(self._parameters.get("string_count", 4))

                result = self._client.read_holding_registers(
                    address, count=count, device_id=self._device_id
                )
                if result.isError():
                    tag["errors"].append(f"Modbus read error: {result}")
                    continue

                value = ModbusTcpClient.convert_from_registers(
                    result.registers, data_type, word_order=self._word_order
                )
                tag["measurements"].append({
                    "raw": value,
                    "cooked": value,
                    "collected": now_ms,
                    "quality": 1.0,
                    "text": None,
                })

            except Exception as e:
                log.warning("Modbus read exception", tag=tag.get("name"), error=str(e))
                tag["errors"].append(str(e))

        return tags

    def write(self, tags: list) -> list:
        now_ms = int(time.time() * 1000)
        for tag in tags:
            tag["errors"] = []
            tag["measurements"] = []

            if tag.get("is_readonly") or tag.get("isReadonly"):
                tag["errors"].append(f'{tag["name"]} is read-only')
                continue

            try:
                address = int(tag.get("address", 0))
                raw_value = tag.get("value")
                data_type, _ = _get_type(tag.get("type"))

                write_value = _coerce_write_value(raw_value, data_type)
                registers = ModbusTcpClient.convert_to_registers(
                    write_value, data_type, word_order=self._word_order
                )

                result = self._client.write_registers(
                    address, registers, device_id=self._device_id
                )
                if result.isError():
                    tag["errors"].append(f"Modbus write error: {result}")
                else:
                    tag["measurements"].append({
                        "raw": write_value,
                        "cooked": write_value,
                        "collected": now_ms,
                        "quality": 1.0,
                        "text": None,
                    })

            except Exception as e:
                log.warning("Modbus write exception", tag=tag.get("name"), error=str(e))
                tag["errors"].append(str(e))

        return tags

    def control(self, parameters: dict) -> dict:
        # Reconnect with new parameters
        if parameters:
            self._parameters.update(parameters)
            self.close()
            self.open(self._parameters)
        return {"status": "ok", "parameters": self._parameters}

    def _create_client(self):
        raise NotImplementedError


class ModbusTCPProcessor(ModbusProcessor):
    """
    Modbus TCP processor.

    Channel parameters:
      host: str          — device IP address (default: 'localhost')
      port: int          — TCP port (default: 502)
      unit: int          — Modbus unit/device ID (default: 1)
      timeout: float     — connection timeout seconds (default: 3)
      word_order: str    — 'big' or 'little' (default: 'big')
    """

    def _create_client(self) -> ModbusTcpClient:
        return ModbusTcpClient(
            host=self._parameters.get("host", "localhost"),
            port=int(self._parameters.get("port", 502)),
            timeout=float(self._parameters.get("timeout", 3)),
        )


class ModbusSerialProcessor(ModbusProcessor):
    """
    Modbus Serial (RTU/ASCII) processor.

    Channel parameters:
      port: str          — serial port (default: '/dev/ttyS0')
      method: str        — 'rtu' or 'ascii' (default: 'rtu')
      baudrate: int      — baud rate (default: 19200)
      bytesize: int      — byte size (default: 8)
      parity: str        — 'N', 'E', 'O' (default: 'N')
      stopbits: int      — stop bits (default: 1)
      timeout: float     — timeout seconds (default: 3)
      unit: int          — Modbus device ID (default: 1)
      word_order: str    — 'big' or 'little' (default: 'big')
    """

    def _create_client(self) -> ModbusSerialClient:
        method = self._parameters.get("method", "rtu").lower()
        framer = FramerType.ASCII if method == "ascii" else FramerType.RTU

        return ModbusSerialClient(
            port=self._parameters.get("port", "/dev/ttyS0"),
            framer=framer,
            baudrate=int(self._parameters.get("baudrate", 19200)),
            bytesize=int(self._parameters.get("bytesize", 8)),
            parity=self._parameters.get("parity", "N"),
            stopbits=int(self._parameters.get("stopbits", 1)),
            timeout=float(self._parameters.get("timeout", 3)),
        )
