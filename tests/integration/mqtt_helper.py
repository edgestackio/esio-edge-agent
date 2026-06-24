"""
MQTT observer helper for integration tests.

Creates a temporary EMQX superuser via the EMQX REST API, subscribes to SpB
topics, and collects messages for test assertion. Cleans up the superuser on exit.

Usage:
    async with MQTTObserver.create(config) as obs:
        # trigger something that causes MQTT publish
        await asyncio.sleep(5)
        assert obs.has_topic_type("NBIRTH")
        assert obs.has_topic_type("DDATA")
"""
import asyncio
import threading
from contextlib import asynccontextmanager
from typing import List, Optional, Tuple

import httpx
import paho.mqtt.client as mqtt


_TEST_USER_ID = "esio-test-observer"
_TEST_USER_PASS = "esio-test-obs-passphrase"


def _emqx_api_url(config) -> str:
    # EMQX admin API — accessible directly on host port 18083
    return "http://localhost:18083"


def _emqx_auth(config) -> tuple:
    return ("edgestack-dev", "edgestack-api-dev-secret")


async def create_emqx_observer_user(config) -> None:
    """Create (or ensure) a superuser MQTT account for the test observer."""
    async with httpx.AsyncClient(auth=_emqx_auth(config), timeout=10) as client:
        resp = await client.post(
            f"{_emqx_api_url(config)}/api/v5/authentication"
            f"/password_based:built_in_database/users",
            json={
                "user_id": _TEST_USER_ID,
                "password": _TEST_USER_PASS,
                "is_superuser": True,
            },
        )
        # 200 = created, 409 = already exists — both are fine
        if resp.status_code not in (200, 201, 409):
            raise RuntimeError(f"Failed to create EMQX test user: {resp.text}")


async def delete_emqx_observer_user(config) -> None:
    """Remove the test observer user from EMQX."""
    async with httpx.AsyncClient(auth=_emqx_auth(config), timeout=10) as client:
        await client.delete(
            f"{_emqx_api_url(config)}/api/v5/authentication"
            f"/password_based:built_in_database/users/{_TEST_USER_ID}",
        )


class MQTTObserver:
    """Subscribe to all SpB topics and collect (topic, payload) tuples."""

    def __init__(self, host: str = "localhost", port: int = 1883):
        self._host = host
        self._port = port
        self._messages: List[Tuple[str, bytes]] = []
        self._connected_event = threading.Event()
        # callback_api_version required by paho-mqtt v2; fall back for older versions
        try:
            self._client = mqtt.Client(
                client_id=f"{_TEST_USER_ID}-client",
                clean_session=True,
                callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            )
        except TypeError:
            self._client = mqtt.Client(client_id=f"{_TEST_USER_ID}-client", clean_session=True)
        self._client.username_pw_set(_TEST_USER_ID, _TEST_USER_PASS)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            client.subscribe("spBv1.0/#", qos=1)
            self._connected_event.set()

    def _on_message(self, client, userdata, msg):
        self._messages.append((msg.topic, bytes(msg.payload)))

    def start(self) -> None:
        self._client.connect(self._host, self._port, keepalive=60)
        self._client.loop_start()
        if not self._connected_event.wait(timeout=10):
            raise RuntimeError(f"MQTT observer failed to connect to {self._host}:{self._port}")

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def topics(self) -> List[str]:
        return [t for t, _ in self._messages]

    def has_topic_type(self, msg_type: str) -> bool:
        """True if any received topic contains the SpB message type (e.g. NBIRTH, DDATA)."""
        return any(f"/{msg_type}/" in t for t in self.topics())

    def messages_of_type(self, msg_type: str) -> List[Tuple[str, bytes]]:
        return [(t, p) for t, p in self._messages if f"/{msg_type}/" in t]

    def clear(self) -> None:
        self._messages.clear()

    @classmethod
    @asynccontextmanager
    async def create(cls, config):
        """Async context manager: creates EMQX user, starts observer, cleans up."""
        await create_emqx_observer_user(config)
        obs = cls()
        obs.start()
        try:
            yield obs
        finally:
            obs.stop()
            await delete_emqx_observer_user(config)
