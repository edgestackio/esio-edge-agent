"""
Unit tests for ModbusTCPProcessor using pymodbus 3.x.
Tests use mocked pymodbus client — no real hardware required.
"""
import pytest
from unittest.mock import MagicMock, patch, PropertyMock

from app.core.drivers.processors.modbus_processor import (
    ModbusTCPProcessor, ModbusSerialProcessor, _get_type, _coerce_write_value
)
from pymodbus.client import ModbusTcpClient


# ── Type mapping ──────────────────────────────────────────────────────────────

def test_type_map_32float():
    dt, count = _get_type("32float")
    assert dt == ModbusTcpClient.DATATYPE.FLOAT32
    assert count == 2


def test_type_map_16uint():
    dt, count = _get_type("16uint")
    assert dt == ModbusTcpClient.DATATYPE.UINT16
    assert count == 1


def test_type_map_unknown_defaults_uint16():
    dt, count = _get_type("unknown_type")
    assert dt == ModbusTcpClient.DATATYPE.UINT16
    assert count == 1


def test_coerce_float():
    dt = ModbusTcpClient.DATATYPE.FLOAT32
    result = _coerce_write_value("72.4", dt)
    assert isinstance(result, float)
    assert abs(result - 72.4) < 0.001


def test_coerce_int():
    dt = ModbusTcpClient.DATATYPE.INT16
    result = _coerce_write_value("42", dt)
    assert result == 42
    assert isinstance(result, int)


# ── ModbusTCPProcessor ────────────────────────────────────────────────────────

@pytest.fixture
def tcp_proc():
    proc = ModbusTCPProcessor()
    return proc


def test_open_calls_connect(tcp_proc):
    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient") as MockClient:
        mock_instance = MagicMock()
        mock_instance.connect.return_value = True
        MockClient.return_value = mock_instance

        tcp_proc.open({"host": "192.168.1.10", "port": "502", "unit": "1"})
        mock_instance.connect.assert_called_once()
        assert tcp_proc._opened is True


def test_open_raises_on_connect_failure(tcp_proc):
    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient") as MockClient:
        mock_instance = MagicMock()
        mock_instance.connect.return_value = False
        MockClient.return_value = mock_instance

        with pytest.raises(ConnectionError):
            tcp_proc.open({"host": "10.0.0.1"})


def _make_proc_with_mock_client(params=None):
    proc = ModbusTCPProcessor()
    mock_client = MagicMock()
    mock_client.connect.return_value = True
    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient",
               return_value=mock_client):
        proc.open(params or {"host": "localhost"})
    return proc, mock_client


def test_read_success():
    proc, mock_client = _make_proc_with_mock_client()

    # Mock a successful float32 read (2 registers)
    mock_result = MagicMock()
    mock_result.isError.return_value = False
    mock_result.registers = [0x4248, 0x0000]  # ~50.0 in IEEE 754
    mock_client.read_holding_registers.return_value = mock_result

    tags = [{"name": "Temp", "address": "40001", "type": "32float", "errors": [], "measurements": []}]

    with patch.object(ModbusTcpClient, "convert_from_registers", return_value=50.0):
        result = proc.read(tags)

    assert result[0]["errors"] == []
    assert len(result[0]["measurements"]) == 1
    assert result[0]["measurements"][0]["cooked"] == 50.0
    assert result[0]["measurements"][0]["quality"] == 1.0


def test_read_modbus_error():
    proc, mock_client = _make_proc_with_mock_client()

    mock_result = MagicMock()
    mock_result.isError.return_value = True
    mock_client.read_holding_registers.return_value = mock_result

    tags = [{"name": "Temp", "address": "40001", "type": "32float"}]
    result = proc.read(tags)

    assert len(result[0]["errors"]) > 0
    assert result[0]["measurements"] == []


def test_read_skips_writeonly_tags():
    proc, _ = _make_proc_with_mock_client()
    tags = [{"name": "SetpointOut", "address": "40010", "type": "32float", "is_writeonly": True}]
    result = proc.read(tags)
    assert len(result[0]["errors"]) == 1
    assert result[0]["measurements"][0]["quality"] == 0.0


def test_write_success():
    proc, mock_client = _make_proc_with_mock_client()

    mock_result = MagicMock()
    mock_result.isError.return_value = False
    mock_client.write_registers.return_value = mock_result

    tags = [{"name": "Setpoint", "address": "40003", "type": "32float", "value": "72.0"}]

    with patch.object(ModbusTcpClient, "convert_to_registers", return_value=[0x4290, 0x0000]):
        result = proc.write(tags)

    mock_client.write_registers.assert_called_once()
    assert result[0]["errors"] == []
    assert len(result[0]["measurements"]) == 1


def test_close_disconnects(tcp_proc):
    mock_client = MagicMock()
    mock_client.connect.return_value = True
    with patch("app.core.drivers.processors.modbus_processor.ModbusTcpClient",
               return_value=mock_client):
        tcp_proc.open({"host": "localhost"})
    tcp_proc.close()
    mock_client.close.assert_called_once()
    assert tcp_proc._opened is False
