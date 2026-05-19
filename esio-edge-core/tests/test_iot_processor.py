"""Unit tests for SimpleIoTProcessor and JSONIoTProcessor."""
import pytest
import time
import threading
from unittest.mock import MagicMock, patch
from app.core.drivers.processors.iot_processor import SimpleIoTProcessor, JSONIoTProcessor


@pytest.fixture
def iot_proc():
    proc = SimpleIoTProcessor()
    # Open without real MQTT - patch the listener
    with patch("app.core.drivers.processors.iot_processor.IoTListener") as MockListener:
        mock_listener = MagicMock()
        MockListener.return_value = mock_listener
        proc.open({"host": "localhost", "port": "1883", "prefix": "sensors", "maxlen": "10"})
    return proc


def test_read_empty_buffer(iot_proc):
    tags = [{"name": "T1", "address": "temp/1", "type": "32float"}]
    result = iot_proc.read(tags)
    assert result[0]["measurements"] == []
    assert result[0]["errors"] == []


def test_value_buffering_and_drain(iot_proc):
    # Simulate incoming MQTT values
    iot_proc._on_value_changed("temp/1", "72.4")
    iot_proc._on_value_changed("temp/1", "73.1")

    tags = [{"name": "T1", "address": "temp/1", "type": "32float"}]
    result = iot_proc.read(tags)

    # Both values should be in measurements
    assert len(result[0]["measurements"]) == 2
    assert result[0]["measurements"][0]["cooked"] == pytest.approx(72.4)
    assert result[0]["measurements"][1]["cooked"] == pytest.approx(73.1)


def test_read_drains_buffer(iot_proc):
    iot_proc._on_value_changed("temp/1", "50.0")
    tags = [{"name": "T1", "address": "temp/1", "type": "32float"}]

    # First read gets value
    result = iot_proc.read(tags)
    assert len(result[0]["measurements"]) == 1

    # Second read gets nothing (buffer drained)
    result2 = iot_proc.read(tags)
    assert len(result2[0]["measurements"]) == 0


def test_writeonly_tag_skipped(iot_proc):
    tags = [{"name": "Cmd", "address": "commands/1", "type": "bool", "is_writeonly": True}]
    result = iot_proc.read(tags)
    assert len(result[0]["errors"]) == 1


def test_json_iot_processor_extracts_value():
    proc = JSONIoTProcessor()
    with patch("app.core.drivers.processors.iot_processor.IoTListener") as MockListener:
        MockListener.return_value = MagicMock()
        proc.open({"host": "localhost", "prefix": "sensors"})

    proc._on_value_changed("temp/1", '{"value": 72.4, "unit": "F"}')
    assert "temp/1" in proc._value_map
    assert list(proc._value_map["temp/1"]) == ["72.4"]


def test_json_iot_processor_ignores_bad_json():
    proc = JSONIoTProcessor()
    with patch("app.core.drivers.processors.iot_processor.IoTListener") as MockListener:
        MockListener.return_value = MagicMock()
        proc.open({"host": "localhost", "prefix": "sensors"})

    proc._on_value_changed("temp/1", "not-json")
    assert "temp/1" not in proc._value_map


def test_thread_safety(iot_proc):
    """Multiple threads writing to value_map concurrently should not corrupt state."""
    def writer():
        for i in range(50):
            iot_proc._on_value_changed("temp/1", str(float(i)))

    threads = [threading.Thread(target=writer) for _ in range(5)]
    for t in threads: t.start()
    for t in threads: t.join()

    assert "temp/1" in iot_proc._value_map
    # maxlen=10, so at most 10 values
    assert len(iot_proc._value_map["temp/1"]) <= 10
