import pytest
from unittest.mock import patch, MagicMock
from app.services.command_service import CommandService


@pytest.fixture
def svc():
    responses = []
    def send_fn(mtype, topic, payload):
        responses.append(payload)
    service = CommandService(core_url="http://localhost:8080", send_fn=send_fn)
    service._responses = responses
    return service


def test_source_list_command(svc):
    with patch("httpx.request") as mock_req:
        mock_req.return_value = MagicMock(
            status_code=200,
            content=b'[]',
            json=lambda: []
        )
        svc.handle({
            "trxid": "abc-123",
            "mtype": "command",
            "payload": {"domain": "config", "resource": "source", "action": "list", "args": {}},
        })
        mock_req.assert_called_once()
        call_args = mock_req.call_args
        assert call_args[0][0] == "GET"
        assert "/api/v1/sources" in call_args[0][1]
    assert svc._responses[-1]["trxid"] == "abc-123"
    assert svc._responses[-1]["status"] == 200


def test_unknown_command_returns_404(svc):
    svc.handle({
        "trxid": "xyz",
        "mtype": "command",
        "payload": {"domain": "unknown", "resource": "thing", "action": "do", "args": {}},
    })
    assert svc._responses[-1]["status"] == 404


def test_device_status_command(svc):
    with patch("httpx.request") as mock_req:
        mock_req.return_value = MagicMock(
            status_code=200, content=b'{}', json=lambda: {"status": "healthy"}
        )
        svc.handle({
            "trxid": "hb-1",
            "mtype": "command",
            "payload": {"domain": "device", "resource": None, "action": "status", "args": {}},
        })
        assert "/api/v1/health" in mock_req.call_args[0][1]
    assert svc._responses[-1]["status"] == 200
