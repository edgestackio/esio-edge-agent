"""
Unit tests for BACnetProcessor.
Uses mock BACpypes3 app — no real BACnet device needed.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from app.core.drivers.processors.bacnet_processor import (
    BACnetProcessor, _parse_address, _to_float
)


# ── Address parsing ───────────────────────────────────────────────────────────

def test_parse_address_two_parts():
    obj, prop = _parse_address("analogInput:1")
    assert obj == "analogInput:1"
    assert prop == "presentValue"


def test_parse_address_three_parts():
    obj, prop = _parse_address("analogValue:5:relinquishDefault")
    assert obj == "analogValue:5"
    assert prop == "relinquishDefault"


def test_parse_address_binary():
    obj, prop = _parse_address("binaryOutput:2:presentValue")
    assert obj == "binaryOutput:2"
    assert prop == "presentValue"


def test_parse_address_invalid():
    with pytest.raises(ValueError):
        _parse_address("not-an-address")


# ── Value coercion ────────────────────────────────────────────────────────────

def test_to_float_numeric():
    assert _to_float(72.5) == 72.5


def test_to_float_string():
    assert _to_float("68.0") == 68.0


def test_to_float_with_value_attr():
    obj = MagicMock()
    obj.value = 45.0
    assert _to_float(obj) == 45.0


# ── BACnetProcessor lifecycle ─────────────────────────────────────────────────

@pytest.fixture
def proc():
    return BACnetProcessor()


def test_initial_state(proc):
    assert proc._app is None
    assert proc._opened is False


def test_open_starts_loop_and_app(proc):
    mock_app = MagicMock()
    mock_app.close = MagicMock()

    with patch("app.core.drivers.processors.bacnet_processor.DeviceObject"), \
         patch("app.core.drivers.processors.bacnet_processor.NormalApplication",
               return_value=mock_app):
        proc.open({"device_address": "192.168.1.10", "local_device_id": "599"})

    assert proc._opened is True
    assert proc._loop is not None
    assert proc._thread is not None
    assert proc._thread.is_alive()
    assert proc._device_address == "192.168.1.10"
    proc.close()


def test_close_stops_loop(proc):
    with patch("app.core.drivers.processors.bacnet_processor.DeviceObject"), \
         patch("app.core.drivers.processors.bacnet_processor.NormalApplication",
               return_value=MagicMock(close=MagicMock())):
        proc.open({"device_address": "127.0.0.1"})

    was_alive = proc._thread.is_alive()
    proc.close()

    assert was_alive is True
    assert proc._opened is False


# ── Read ──────────────────────────────────────────────────────────────────────

@pytest.fixture
def open_proc():
    """BACnetProcessor with a mocked NormalApplication."""
    p = BACnetProcessor()
    mock_app = MagicMock()
    mock_app.read_property = AsyncMock(return_value=72.5)
    mock_app.write_property = AsyncMock(return_value=None)
    mock_app.who_is = MagicMock()
    mock_app.close = MagicMock()

    with patch("app.core.drivers.processors.bacnet_processor.DeviceObject"), \
         patch("app.core.drivers.processors.bacnet_processor.NormalApplication",
               return_value=mock_app):
        p.open({"device_address": "127.0.0.1", "read_timeout": "5"})

    p._mock_app = mock_app
    yield p
    p.close()


def test_read_success(open_proc):
    tags = [{"name": "SupplyAirTemp", "address": "analogInput:1", "type": "32float"}]
    result = open_proc.read(tags)
    assert result[0]["errors"] == []
    assert len(result[0]["measurements"]) == 1
    assert result[0]["measurements"][0]["cooked"] == 72.5
    assert result[0]["measurements"][0]["quality"] == 1.0


def test_read_calls_correct_address(open_proc):
    tags = [{"name": "Setpoint", "address": "analogValue:1:presentValue", "type": "32float"}]
    open_proc.read(tags)
    open_proc._mock_app.read_property.assert_called_once_with(
        "127.0.0.1", "analogValue:1", "presentValue"
    )


def test_read_skips_writeonly(open_proc):
    tags = [{"name": "Cmd", "address": "analogOutput:1", "type": "32float", "is_writeonly": True}]
    result = open_proc.read(tags)
    assert len(result[0]["errors"]) == 1
    assert result[0]["measurements"][0]["quality"] == 0.0
    open_proc._mock_app.read_property.assert_not_called()


def test_read_handles_exception(open_proc):
    open_proc._mock_app.read_property = AsyncMock(side_effect=Exception("connection refused"))
    tags = [{"name": "T", "address": "analogInput:1", "type": "32float"}]
    result = open_proc.read(tags)
    assert "connection refused" in result[0]["errors"][0]
    assert result[0]["measurements"] == []


# ── Write ─────────────────────────────────────────────────────────────────────

def test_write_success(open_proc):
    tags = [{"name": "Setpoint", "address": "analogValue:1", "type": "32float", "value": "72.0"}]
    result = open_proc.write(tags)
    assert result[0]["errors"] == []
    assert len(result[0]["measurements"]) == 1
    open_proc._mock_app.write_property.assert_called_once()


def test_write_skips_readonly(open_proc):
    tags = [{"name": "AI", "address": "analogInput:1", "type": "32float",
             "value": "50.0", "is_readonly": True}]
    result = open_proc.write(tags)
    assert "read-only" in result[0]["errors"][0]
    open_proc._mock_app.write_property.assert_not_called()


def test_write_uses_priority(open_proc):
    open_proc._write_priority = 12
    tags = [{"name": "S", "address": "analogValue:1", "type": "32float", "value": "70.0"}]
    open_proc.write(tags)
    call_kwargs = open_proc._mock_app.write_property.call_args.kwargs
    assert call_kwargs.get("priority") == 12


# ── Control ───────────────────────────────────────────────────────────────────

def test_control_who_is(open_proc):
    result = open_proc.control({"action": "who_is"})
    assert result["action"] == "who_is"
    open_proc._mock_app.who_is.assert_called_once()


def test_control_reconnect(open_proc):
    result = open_proc.control({"action": "reconnect", "device_address": "10.0.0.5"})
    assert open_proc._device_address == "10.0.0.5"


def test_control_unknown_action(open_proc):
    result = open_proc.control({"action": "unknown"})
    assert "error" in result
