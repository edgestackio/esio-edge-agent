import pytest
import time
from app.core.drivers.processors.mock_processor import MockProcessor


def test_open_sets_range():
    p = MockProcessor()
    p.open({"min": "10", "max": "50"})
    assert p._min == 10.0
    assert p._max == 50.0
    p.close()
    p.shutdown()


def test_read_within_range():
    p = MockProcessor()
    p.open({"min": "20", "max": "30"})
    tags = [{"name": "T1", "parameters": {}}]
    result = p.read(tags)
    cooked = result[0]["measurements"][0]["cooked"]
    assert 20.0 <= cooked <= 30.0
    assert result[0]["measurements"][0]["quality"] == 1.0
    assert len(result[0]["errors"]) == 0
    p.close()
    p.shutdown()


def test_write_succeeds():
    p = MockProcessor()
    p.open({})
    tags = [{"name": "T1", "value": 42.0, "parameters": {}}]
    result = p.write(tags)
    assert result[0]["errors"] == []
    p.close()
    p.shutdown()


def test_control_updates_range():
    p = MockProcessor()
    p.open({})
    result = p.control({"min": "5", "max": "95"})
    assert result["min"] == 5.0
    assert result["max"] == 95.0
    p.close()
    p.shutdown()
