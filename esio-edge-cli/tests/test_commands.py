"""Tests for the command parser."""
import pytest
from commands import parse, _parse_kvs, _get_limit


def test_parse_config_source_list():
    cmd = parse("config source list")
    assert cmd["type"] == "http"
    assert cmd["domain"] == "config"
    assert cmd["resource"] == "source"
    assert cmd["action"] == "list"


def test_parse_config_channel_define_with_kvs():
    cmd = parse("config channel define MY_CH processor=modbus_tcp host=192.168.1.10 enabled=true")
    assert cmd["args"]["name"] == "MY_CH"
    body = cmd["args"]["body"]
    assert body["processor"] == "modbus_tcp"
    assert body["parameters"]["host"] == "192.168.1.10"
    assert body["enabled"] == "true"


def test_parse_processor_pull():
    cmd = parse("processor pull HVAC_UNIT_01")
    assert cmd["domain"] == "processor"
    assert cmd["action"] == "pull"
    assert cmd["args"]["source"] == "HVAC_UNIT_01"
    assert cmd["args"]["save"] is False


def test_parse_processor_pull_with_save():
    cmd = parse("processor pull HVAC_UNIT_01 --save")
    assert cmd["args"]["save"] is True


def test_parse_processor_write():
    cmd = parse("processor write HVAC_UNIT_01 Setpoint 72.0")
    assert cmd["action"] == "write"
    assert cmd["args"]["source"] == "HVAC_UNIT_01"
    assert cmd["args"]["tag"] == "Setpoint"
    assert cmd["args"]["value"] == "72.0"


def test_parse_historian_list():
    cmd = parse("historian list HVAC_UNIT_01")
    assert cmd["domain"] == "historian"
    assert cmd["action"] == "list"
    assert cmd["args"]["source"] == "HVAC_UNIT_01"
    assert cmd["args"]["limit"] == 10


def test_parse_historian_list_with_limit():
    cmd = parse("historian list HVAC_UNIT_01 --limit 25")
    assert cmd["args"]["limit"] == 25


def test_parse_historian_show():
    cmd = parse("historian show HVAC_UNIT_01 SupplyAirTemp --limit 5")
    assert cmd["action"] == "show"
    assert cmd["args"]["tag"] == "SupplyAirTemp"
    assert cmd["args"]["limit"] == 5


def test_parse_device_status():
    cmd = parse("device status")
    assert cmd["domain"] == "device"
    assert cmd["action"] == "status"


def test_parse_settings_set():
    cmd = parse("config settings set historian_retention_days 60")
    assert cmd["resource"] == "settings"
    assert cmd["action"] == "set"
    assert cmd["args"]["body"] == {"historian_retention_days": "60"}


def test_parse_exit():
    assert parse("exit")["type"] == "exit"
    assert parse("quit")["type"] == "exit"


def test_parse_empty():
    assert parse("   ") is None
    assert parse("") is None


def test_parse_help():
    cmd = parse("help")
    assert cmd["type"] == "help"
    assert cmd["topic"] is None


def test_parse_help_with_topic():
    cmd = parse("help processor")
    assert cmd["topic"] == "processor"


def test_parse_unknown():
    cmd = parse("blah blah")
    assert cmd["type"] == "error"


def test_parse_kvs():
    result = _parse_kvs(["a=1", "b=hello", "c=foo=bar"])
    assert result == {"a": "1", "b": "hello", "c": "foo=bar"}


def test_get_limit_default():
    assert _get_limit([]) == 10


def test_get_limit_flag():
    assert _get_limit(["--limit", "25"]) == 25


def test_get_limit_equals():
    assert _get_limit(["--limit=50"]) == 50
