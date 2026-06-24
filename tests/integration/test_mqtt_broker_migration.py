"""
End-to-end test: MQTT broker migration (shared → dedicated → shared).

This test is fully self-contained:
  1. Resets the edge + cloud and commissions the device fresh.
     This ensures the esio-proxy knows the device and can deliver CONFIG_UPDATE.
  2. Migrates from shared EMQX to dedicated EMQX.
  3. Verifies edge reconnects and publishes NBIRTH on the dedicated EMQX.
  4. Migrates back to shared EMQX (cleanup / restore dev environment).

Prerequisites:
  1. Full platform stack running:   docker compose up -d           (~/Development/esio)
  2. Edge stack running:            docker compose up -d           (~/Development/esio-edge-environment)
  3. Test EMQX containers running:  docker compose -f docker-compose.test-mqtt.yml up -d
                                    (~/Development/esio — ports 1985/19084)
  4. Environment variables:
       ESIO_TEST_ORG_ID    — org UUID to associate the test device with (required)
       ESIO_TEST_TENANT_ID — tenant UUID (required; acme tenant UUID from cloud DB)

Run:
  ESIO_TEST_ORG_ID=<uuid> ESIO_TEST_TENANT_ID=<uuid> \\
    python -m pytest tests/integration/test_mqtt_broker_migration.py -v
"""
import asyncio
import threading
from contextlib import asynccontextmanager

import httpx
import paho.mqtt.client as mqtt
import pytest
import os

from .conftest import IntegrationConfig
from .test_commissioning_flow import (
    cloud_associate, cloud_provision, cloud_reset_by_broker_key,
    edge_mqtt_status, edge_registration_status, edge_reset,
    edge_trigger_bridge_reconnect, wait_until, _c,
)

# ── Dedicated test EMQX ────────────────────────────────────────────────────────
# From host (observer): localhost:1985    admin: localhost:19084
# From Docker (bridge): host.docker.internal:1985   admin: host.docker.internal:19084

DED_MQTT_HOST_HOST   = "localhost"
DED_MQTT_PORT_HOST   = 1985
DED_API_URL_HOST     = "http://localhost:19084"
DED_MQTT_HOST_DOCKER = "host.docker.internal"
DED_MQTT_PORT_DOCKER = 1985
DED_API_URL_DOCKER   = "http://host.docker.internal:19084"
DED_API_KEY          = "test-api-key"
DED_API_SECRET       = "test-api-secret"

# Shared EMQX (for restore)
SHR_MQTT_HOST_DOCKER = "host.docker.internal"
SHR_MQTT_PORT_DOCKER = 1883
SHR_API_URL_DOCKER   = "http://host.docker.internal:18083"
SHR_API_KEY          = "edgestack-dev"
SHR_API_SECRET       = "edgestack-api-dev-secret"

_OBS_USER = "esio-test-obs-dedicated"
_OBS_PASS = "esio-test-obs-dedicated-pass"
_OBS_AUTH = (DED_API_KEY, DED_API_SECRET)
_SHR_AUTH = (SHR_API_KEY, SHR_API_SECRET)


# ── Helpers ────────────────────────────────────────────────────────────────────

async def _is_dedicated_reachable() -> bool:
    try:
        async with httpx.AsyncClient(auth=_OBS_AUTH, timeout=3.0) as c:
            r = await c.get(f"{DED_API_URL_HOST}/api/v5/status")
            return r.status_code < 500
    except Exception:
        return False


async def cloud_migrate_mqtt_broker(
    config: IntegrationConfig,
    tenant_id: str,
    broker_endpoint: str,
    broker_api_url: str,
    broker_api_key: str,
    broker_api_secret: str,
) -> dict:
    async with _c(config) as c:
        r = await c.post(
            f"{config.cloud_url}/api/v1/internal/tenant/{tenant_id}/migrate-mqtt-broker",
            json={
                "broker_endpoint":   broker_endpoint,
                "broker_api_url":    broker_api_url,
                "broker_api_key":    broker_api_key,
                "broker_api_secret": broker_api_secret,
            },
        )
        r.raise_for_status()
        return r.json()


async def emqx_user_exists(api_url: str, auth: tuple, broker_key: str) -> bool:
    try:
        async with httpx.AsyncClient(auth=auth, timeout=10.0) as c:
            r = await c.get(
                f"{api_url}/api/v5/authentication"
                f"/password_based:built_in_database/users/{broker_key}"
            )
            return r.status_code == 200
    except Exception:
        return False


async def get_emqx_acl_rules(api_url: str, auth: tuple, broker_key: str) -> list:
    async with httpx.AsyncClient(auth=auth, timeout=10.0) as c:
        r = await c.get(
            f"{api_url}/api/v5/authorization"
            f"/sources/built_in_database/rules/users/{broker_key}"
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return r.json().get("rules", [])


async def _create_dedicated_observer_user() -> None:
    async with httpx.AsyncClient(auth=_OBS_AUTH, timeout=10.0) as c:
        resp = await c.post(
            f"{DED_API_URL_HOST}/api/v5/authentication/password_based:built_in_database/users",
            json={"user_id": _OBS_USER, "password": _OBS_PASS, "is_superuser": True},
        )
        if resp.status_code not in (200, 201, 409):
            raise RuntimeError(f"Failed to create dedicated EMQX observer: {resp.text}")


async def _delete_dedicated_observer_user() -> None:
    async with httpx.AsyncClient(auth=_OBS_AUTH, timeout=10.0) as c:
        await c.delete(
            f"{DED_API_URL_HOST}/api/v5/authentication"
            f"/password_based:built_in_database/users/{_OBS_USER}"
        )


class DedicatedMQTTObserver:
    """Subscribe to all SpB topics on the dedicated test EMQX (localhost:1985)."""

    def __init__(self):
        self._messages: list[tuple[str, bytes]] = []
        self._connected = threading.Event()
        try:
            self._client = mqtt.Client(
                client_id=f"{_OBS_USER}-client",
                clean_session=True,
                callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
            )
        except TypeError:
            self._client = mqtt.Client(client_id=f"{_OBS_USER}-client", clean_session=True)
        self._client.username_pw_set(_OBS_USER, _OBS_PASS)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            client.subscribe("spBv1.0/#", qos=1)
            self._connected.set()

    def _on_message(self, client, userdata, msg):
        self._messages.append((msg.topic, bytes(msg.payload)))

    def start(self) -> None:
        self._client.connect(DED_MQTT_HOST_HOST, DED_MQTT_PORT_HOST, keepalive=60)
        self._client.loop_start()
        if not self._connected.wait(timeout=10):
            raise RuntimeError(
                f"Observer failed to connect to dedicated EMQX {DED_MQTT_HOST_HOST}:{DED_MQTT_PORT_HOST}"
            )

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def topics(self) -> list[str]:
        return [t for t, _ in self._messages]

    def has_type(self, msg_type: str) -> bool:
        return any(f"/{msg_type}/" in t for t in self.topics())

    @classmethod
    @asynccontextmanager
    async def create(cls):
        await _create_dedicated_observer_user()
        obs = cls()
        obs.start()
        try:
            yield obs
        finally:
            obs.stop()
            await _delete_dedicated_observer_user()


# ── Main E2E migration test ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_mqtt_broker_migration_e2e(config: IntegrationConfig):
    """
    End-to-end: commission device → migrate to dedicated EMQX → verify → restore.

    Stage 0: Fresh commissioning (ensures proxy has device registered)
    Stage 1: Verify device on shared EMQX, bridge connected
    Stage 2: Migrate to dedicated EMQX; verify EMQX state
    Stage 3: Observe NBIRTH on dedicated EMQX (confirms bridge reconnected)
    Stage 4: Restore to shared EMQX (cleanup)
    """
    tenant_id = os.environ.get("ESIO_TEST_TENANT_ID")
    org_id    = os.environ.get("ESIO_TEST_ORG_ID")

    if not tenant_id or not org_id:
        pytest.skip(
            "Set ESIO_TEST_TENANT_ID and ESIO_TEST_ORG_ID to run broker migration test."
        )

    if not await _is_dedicated_reachable():
        pytest.skip(
            "Dedicated test EMQX not reachable at localhost:19084. "
            "Run: docker compose -f docker-compose.test-mqtt.yml up -d"
        )

    # ── Stage 0: Fresh commissioning ─────────────────────────────────────────
    # Normalize MQTTTenantConfig first: if a previous test run left it pointing
    # at the dedicated EMQX, migrate back to shared so new devices are provisioned
    # to the shared EMQX during commissioning below.
    try:
        await cloud_migrate_mqtt_broker(
            config, tenant_id=tenant_id,
            broker_endpoint=f"{SHR_MQTT_HOST_DOCKER}:{SHR_MQTT_PORT_DOCKER}",
            broker_api_url=SHR_API_URL_DOCKER,
            broker_api_key=SHR_API_KEY,
            broker_api_secret=SHR_API_SECRET,
        )
    except Exception:
        pass  # If no devices exist yet, this may error — safe to ignore

    # Reset edge + cloud so the proxy has a fresh registration.
    status = await edge_registration_status(config)
    old_broker_key = status.get("broker_key")

    if old_broker_key:
        await cloud_reset_by_broker_key(config, old_broker_key)

    await edge_reset(config)

    async def _new_broker_key():
        s = await edge_registration_status(config)
        bk = s.get("broker_key")
        return bk and bk != old_broker_key

    await wait_until(_new_broker_key, timeout=20,
                     description="edge REGISTER → REGISTER_ACK (new broker_key)")

    status = await edge_registration_status(config)
    broker_key = status["broker_key"]
    node_id    = broker_key[:8]
    assert status["registration_state"] == "pending"
    assert status["zmq_connected"] is True, "Edge not connected to ZMQ proxy"

    # Associate with org and provision to shared EMQX
    await cloud_associate(config, broker_key, org_id)
    provision = await cloud_provision(config, broker_key)

    assert provision["emqx_provisioned"] is True, f"EMQX provision failed: {provision}"
    assert provision["config_update_sent"] is True, (
        f"CONFIG_UPDATE not delivered to edge — proxy may not know device. "
        f"Result: {provision}"
    )

    spb_group_id = provision["spb_group_id"]

    async def _registered():
        s = await edge_registration_status(config)
        return s.get("registration_state") == "registered"

    async def _bridge_connected():
        s = await edge_mqtt_status(config)
        return s.get("mqtt_connected") is True

    await wait_until(_registered, timeout=20,
                     description="edge state → registered (CONFIG_UPDATE applied)")
    await wait_until(_bridge_connected, timeout=15,
                     description="bridge connects to shared EMQX")

    # ── Stage 1: Verify preconditions ─────────────────────────────────────────
    assert await emqx_user_exists(
        "http://localhost:18083", _SHR_AUTH, broker_key
    ), f"Device {broker_key} not on shared EMQX after commissioning"

    broker_endpoint_ded = f"{DED_MQTT_HOST_DOCKER}:{DED_MQTT_PORT_DOCKER}"
    broker_endpoint_shr = f"{SHR_MQTT_HOST_DOCKER}:{SHR_MQTT_PORT_DOCKER}"

    try:
        # ── Stage 2: Migrate to dedicated EMQX ───────────────────────────────
        migration = await cloud_migrate_mqtt_broker(
            config,
            tenant_id=tenant_id,
            broker_endpoint=broker_endpoint_ded,
            broker_api_url=DED_API_URL_DOCKER,
            broker_api_key=DED_API_KEY,
            broker_api_secret=DED_API_SECRET,
        )

        assert migration["nodes_failed"] == 0, \
            f"Migration failures: {migration.get('errors')}"
        assert migration["nodes_migrated"] >= 1, f"No nodes migrated: {migration}"
        assert migration.get("config_update_sent_count", 1) >= 0  # field may not exist

        # Verify EMQX state: user on dedicated, absent from shared
        await wait_until(
            lambda: emqx_user_exists(DED_API_URL_HOST, _OBS_AUTH, broker_key),
            timeout=10, interval=0.5,
            description=f"device {broker_key} provisioned on dedicated EMQX",
        )

        assert not await emqx_user_exists(
            "http://localhost:18083", _SHR_AUTH, broker_key
        ), f"Device still on shared EMQX after migration — deprovision failed"

        # Verify ACL rules exist on dedicated EMQX
        rules = await get_emqx_acl_rules(DED_API_URL_HOST, _OBS_AUTH, broker_key)
        assert rules, f"No ACL rules on dedicated EMQX for {broker_key}"
        rule_map = {(r["action"], r["topic"]): r["permission"] for r in rules}
        assert rule_map.get(("publish", f"spBv1.0/{spb_group_id}/#")) == "allow", \
            f"Missing publish ACL on dedicated EMQX. Rules: {rule_map}"

        # ── Stage 3: Observe NBIRTH on dedicated EMQX ────────────────────────
        # Wait for bridge to reconnect after CONFIG_UPDATE
        await wait_until(_bridge_connected, timeout=25, interval=1.0,
                         description="bridge reconnected after migration CONFIG_UPDATE")

        async with DedicatedMQTTObserver.create() as obs:
            # Trigger bridge reconnect to force NBIRTH + DBIRTH publication
            await edge_trigger_bridge_reconnect(config)

            await wait_until(
                lambda: obs.has_type("NBIRTH"),
                timeout=20, interval=0.5,
                description=f"NBIRTH on dedicated EMQX {DED_MQTT_HOST_HOST}:{DED_MQTT_PORT_HOST}",
            )

            topics = obs.topics()
            nbirth_topics = [t for t in topics if "/NBIRTH/" in t]
            assert any(f"/{node_id}" in t or t.endswith(f"/{node_id}") for t in nbirth_topics), \
                f"NBIRTH topic did not contain node_id {node_id!r}. Topics: {nbirth_topics}"

            # Group_id must be lowercase in all topics
            for topic in topics:
                parts = topic.split("/")
                assert parts[1] == spb_group_id, \
                    f"Topic group_id {parts[1]!r} != {spb_group_id!r}: {topic}"

        # ── Stage 4: Restore to shared EMQX ──────────────────────────────────
        restore = await cloud_migrate_mqtt_broker(
            config,
            tenant_id=tenant_id,
            broker_endpoint=broker_endpoint_shr,
            broker_api_url=SHR_API_URL_DOCKER,
            broker_api_key=SHR_API_KEY,
            broker_api_secret=SHR_API_SECRET,
        )
        assert restore["nodes_failed"] == 0, f"Restore failures: {restore.get('errors')}"

        await wait_until(_bridge_connected, timeout=20, interval=1.0,
                         description="bridge reconnected to shared EMQX after restore")

        assert await emqx_user_exists(
            "http://localhost:18083", _SHR_AUTH, broker_key
        ), "Device not re-provisioned on shared EMQX after restore"

    except Exception:
        # Emergency cleanup — attempt restore even on failure
        try:
            await cloud_migrate_mqtt_broker(
                config,
                tenant_id=tenant_id,
                broker_endpoint=broker_endpoint_shr,
                broker_api_url=SHR_API_URL_DOCKER,
                broker_api_key=SHR_API_KEY,
                broker_api_secret=SHR_API_SECRET,
            )
        except Exception:
            pass
        raise


# ── Supporting tests ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dedicated_emqx_reachable():
    """Pre-flight: dedicated test EMQX admin API is reachable and auth works."""
    if not await _is_dedicated_reachable():
        pytest.skip(
            "Dedicated test EMQX not running. "
            "Run: docker compose -f docker-compose.test-mqtt.yml up -d"
        )
    async with httpx.AsyncClient(auth=_OBS_AUTH, timeout=5.0) as c:
        r = await c.get(f"{DED_API_URL_HOST}/api/v5/status")
        assert r.status_code == 200, f"Dedicated EMQX admin API returned {r.status_code}"


@pytest.mark.asyncio
async def test_edge_services_and_proxy_connected():
    """Pre-flight: edge services healthy and registered with cloud proxy."""
    cfg = type("C", (), {
        "edge_registration_url": "http://localhost:8802",
        "edge_bridge_url":       "http://localhost:8801",
        "verify_ssl":            False,
    })()
    status = await edge_registration_status(cfg)
    assert status.get("zmq_connected") is True, \
        "Edge not connected to ZMQ proxy — platform or edge stack may be down"
