import pytest
from unittest.mock import patch, MagicMock
from app.services.registration_service import RegistrationService


@pytest.fixture
def svc():
    return RegistrationService(
        core_url="http://localhost:8080",
        bridge_url="http://localhost:8081",
        spb_group_id="TestGroup",
        firmware_version="1.0.0",
        software_version="0.1.0",
        platform="test",
    )


def test_initial_state(svc):
    assert svc.state == "unregistered"


def test_build_register_payload(svc):
    payload = svc.build_register_payload("test-public-key")
    assert payload["firmware_version"] == "1.0.0"
    assert payload["spb_group_id"] == "TestGroup"
    assert payload["curve_public_key"] == "test-public-key"


def test_on_connected_returns_payload(svc):
    payload = svc.on_connected("my-public-key")
    assert "firmware_version" in payload
    assert "curve_public_key" in payload


def test_handle_register_ack_updates_state(svc):
    with patch("httpx.patch") as mock_patch:
        mock_patch.return_value = MagicMock(status_code=200)
        svc.handle_register_ack({
            "broker_key": "bk-123",
            "spb_node_id": "node-001",
            "state": "pending",
        })
    assert svc.state == "pending"


def test_handle_config_update_calls_core(svc):
    with patch("httpx.patch") as mock_patch, patch("httpx.post") as mock_post:
        mock_patch.return_value = MagicMock(status_code=200)
        mock_post.return_value = MagicMock(status_code=200)
        svc.handle_config_update({
            "spb_mqtt_host": "new-broker.example.com",
            "spb_mqtt_port": 8883,
            "registration_state": "registered",
        })
        mock_patch.assert_called_once()
        mock_post.assert_called_once()  # bridge reload
    assert svc.state == "registered"
