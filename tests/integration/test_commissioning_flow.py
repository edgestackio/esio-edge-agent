"""
Integration test: full device commissioning flow.

Manufacturing → Registration → OEM Provisioning → MQTT Connect →
Customer Claim → MQTT Data Verification (NBIRTH, DBIRTH, DDATA)

Topic structure (esio-spb-builder always lowercases group_id):
  spBv1.0/{group_id}/{msg_type}/{node_id}[/{device_id}]
  e.g. spBv1.0/default/NBIRTH/18ebbe32
       spBv1.0/default/DBIRTH/18ebbe32/HVAC_UNIT_01
       spBv1.0/default/DDATA/18ebbe32/HVAC_UNIT_01

EMQX ACL rules are provisioned per-device:
  publish   spBv1.0/{group_id.lower()}/#
  subscribe spBv1.0/{group_id.lower()}/NCMD/{node_id}
  subscribe spBv1.0/{group_id.lower()}/DCMD/{node_id}/#
  subscribe spBv1.0/STATE/#

Where node_id = broker_key[:8]  (what SpBBuilder uses as spb_node_id)

Run:
  ESIO_TEST_ORG_ID=<org-uuid> python -m pytest tests/integration/ -v
  ESIO_TEST_ENV=esiotest ESIO_TEST_ORG_ID=<org-uuid> python -m pytest tests/integration/ -v
"""
import asyncio
import os
from contextlib import asynccontextmanager
from typing import Optional

import httpx
import pytest

from .conftest import IntegrationConfig
from .mqtt_helper import MQTTObserver


# ── Polling helper ────────────────────────────────────────────────────────────

async def wait_until(condition, timeout=30.0, interval=1.0, description="condition"):
    """Poll condition (sync or async) until truthy or timeout."""
    deadline = asyncio.get_event_loop().time() + timeout
    last_exc = None
    while asyncio.get_event_loop().time() < deadline:
        try:
            result = condition()
            if asyncio.iscoroutine(result):
                result = await result
            if result:
                return result
        except Exception as e:
            last_exc = e
        await asyncio.sleep(interval)
    msg = f"Timeout ({timeout}s) waiting for: {description}"
    if last_exc:
        msg += f" — last error: {last_exc}"
    pytest.fail(msg)


# ── API client ────────────────────────────────────────────────────────────────

def _c(config: IntegrationConfig) -> httpx.AsyncClient:
    return httpx.AsyncClient(verify=config.verify_ssl, timeout=15.0)


# ── Cloud API helpers ─────────────────────────────────────────────────────────

async def cloud_reset_by_broker_key(config, broker_key: str) -> dict:
    async with _c(config) as c:
        r = await c.delete(
            f"{config.cloud_url}/api/v1/internal/proxy/nodes/by-broker-key/{broker_key}"
        )
        if r.status_code == 404:
            return {"reset": False, "reason": "not_found", "org_id": None}
        r.raise_for_status()
        return r.json()


async def cloud_associate(config, broker_key: str, org_id: str) -> dict:
    async with _c(config) as c:
        r = await c.post(
            f"{config.cloud_url}/api/v1/internal/proxy/nodes"
            f"/by-broker-key/{broker_key}/associate",
            json={"org_id": org_id, "status": "registered"},
        )
        r.raise_for_status()
        return r.json()


async def cloud_provision(config, broker_key: str) -> dict:
    async with _c(config) as c:
        r = await c.post(
            f"{config.cloud_url}/api/v1/internal/proxy/nodes"
            f"/by-broker-key/{broker_key}/provision"
        )
        r.raise_for_status()
        return r.json()


async def cloud_claim(config, broker_key: str, org_id: str = None) -> dict:
    async with _c(config) as c:
        r = await c.post(
            f"{config.cloud_url}/api/v1/internal/proxy/nodes"
            f"/by-broker-key/{broker_key}/claim",
            json={"org_id": org_id} if org_id else {},
        )
        r.raise_for_status()
        return r.json()


async def cloud_emqx_acl(config, broker_key: str) -> list:
    """Return EMQX ACL rules for this device from the EMQX admin API."""
    async with httpx.AsyncClient(
        auth=("edgestack-dev", "edgestack-api-dev-secret"), timeout=10.0
    ) as c:
        r = await c.get(
            f"http://localhost:18083/api/v5/authorization"
            f"/sources/built_in_database/rules/users/{broker_key}"
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return r.json().get("rules", [])


# ── Edge API helpers ──────────────────────────────────────────────────────────

async def edge_registration_status(config) -> dict:
    async with _c(config) as c:
        r = await c.get(f"{config.edge_registration_url}/api/v1/cloud/status")
        r.raise_for_status()
        return r.json()


async def edge_mqtt_status(config) -> dict:
    async with _c(config) as c:
        r = await c.get(f"{config.edge_bridge_url}/api/v1/cloud/status")
        r.raise_for_status()
        return r.json()


async def edge_reset(config) -> dict:
    async with _c(config) as c:
        r = await c.post(f"{config.edge_registration_url}/api/v1/internal/reset")
        r.raise_for_status()
        return r.json()


async def edge_trigger_bridge_reconnect(config) -> None:
    """Force bridge MQTT reconnect — triggers NBIRTH + DBIRTH."""
    async with _c(config) as c:
        await c.post(f"{config.edge_bridge_url}/api/v1/settings/reload", json={})


# ── Main test ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_commissioning_manufacturing_to_claim(config: IntegrationConfig):
    """
    Full commissioning flow: manufacturing → registration → provisioning →
    customer claim → MQTT data verification.

    Stage 1 (Manufacturing / First Boot):
      - Edge has Curve keypair (pre-generated; soft reset keeps it)
      - Edge sends REGISTER → cloud assigns broker_key (state=pending)

    Stage 2 (OEM Association):
      - Cloud associates device with org
      - Cloud provisions EMQX credentials and ACL rules
      - Cloud pushes CONFIG_UPDATE to edge
      - Edge bridge reconnects to EMQX

    Stage 3 (MQTT Verification):
      - Observer subscribes to spBv1.0/#
      - Trigger reconnect → NBIRTH + DBIRTH published for all sources
      - APScheduler generates DDATA (report_on_scan=True)

    Stage 4 (Customer Claim):
      - State transitions registered → claimed
      - MQTT data continues flowing
    """
    org_id = os.environ.get("ESIO_TEST_ORG_ID")

    # ── Stage 1: Manufacturing reset ──────────────────────────────────────────
    status = await edge_registration_status(config)
    old_broker_key = status.get("broker_key")
    saved_org_id = org_id  # from env var

    if old_broker_key:
        reset_result = await cloud_reset_by_broker_key(config, old_broker_key)
        if not saved_org_id:
            saved_org_id = reset_result.get("org_id")

    await edge_reset(config)

    # Wait for REGISTER_ACK — new broker_key different from the one we just deleted
    async def _new_broker_key():
        s = await edge_registration_status(config)
        bk = s.get("broker_key")
        return bk and bk != old_broker_key

    await wait_until(_new_broker_key, timeout=20,
                     description="edge REGISTER → REGISTER_ACK (new broker_key)")

    status = await edge_registration_status(config)
    broker_key = status["broker_key"]
    node_id = broker_key[:8]  # spb_node_id used in SpB topics

    assert status["registration_state"] == "pending"
    assert status["zmq_connected"] is True

    # ── Stage 2: OEM association + provisioning ───────────────────────────────
    if not saved_org_id:
        pytest.skip("Set ESIO_TEST_ORG_ID env var to run provisioning stages")

    await cloud_associate(config, broker_key, saved_org_id)

    provision = await cloud_provision(config, broker_key)
    assert provision["emqx_provisioned"] is True, f"EMQX provision failed: {provision}"
    assert provision["config_update_sent"] is True, \
        f"CONFIG_UPDATE not delivered (device offline?): {provision}"

    spb_group_id = provision["spb_group_id"]  # lowercase group_id used in topics

    # Verify EMQX ACL rules match the actual topic structure
    rules = await cloud_emqx_acl(config, broker_key)
    assert rules, f"No EMQX ACL rules for {broker_key} — provisioning failed silently"

    rule_topics = {(r["action"], r["topic"]): r["permission"] for r in rules}

    # Publish rule must cover all SpB topics for this group (lowercase)
    assert ("publish", f"spBv1.0/{spb_group_id}/#") in rule_topics, \
        f"Missing publish ACL for spBv1.0/{spb_group_id}/#\nRules: {rule_topics}"
    assert rule_topics[("publish", f"spBv1.0/{spb_group_id}/#")] == "allow"

    # Subscribe rules must use the short node_id (broker_key[:8]) — matches SpBBuilder
    ncmd_topic = f"spBv1.0/{spb_group_id}/NCMD/{node_id}"
    dcmd_topic  = f"spBv1.0/{spb_group_id}/DCMD/{node_id}/#"
    assert ("subscribe", ncmd_topic) in rule_topics, \
        f"Missing NCMD subscribe ACL: {ncmd_topic}\nRules: {rule_topics}"
    assert ("subscribe", dcmd_topic) in rule_topics, \
        f"Missing DCMD subscribe ACL: {dcmd_topic}\nRules: {rule_topics}"

    # Wait for edge to process CONFIG_UPDATE (state → registered)
    async def _registered():
        s = await edge_registration_status(config)
        return s.get("registration_state") == "registered"

    await wait_until(_registered, timeout=20,
                     description="CONFIG_UPDATE applied → state=registered")

    # Wait for bridge to connect to EMQX
    async def _mqtt_connected():
        s = await edge_mqtt_status(config)
        return s.get("mqtt_connected") is True

    await wait_until(_mqtt_connected, timeout=15,
                     description="bridge connects to EMQX with provisioned credentials")

    # ── Stage 3: MQTT message verification ────────────────────────────────────
    async with MQTTObserver.create(config) as obs:
        # Force a bridge reconnect to trigger NBIRTH + DBIRTH publication
        await edge_trigger_bridge_reconnect(config)

        # NBIRTH — published automatically on every MQTT connect
        expected_nbirth = f"spBv1.0/{spb_group_id}/NBIRTH/{node_id}"
        await wait_until(
            lambda: any(t == expected_nbirth for t in obs.topics()),
            timeout=15, interval=0.5,
            description=f"NBIRTH on {expected_nbirth}",
        )

        # DBIRTH — one per configured source, published after NBIRTH
        expected_dbirth_prefix = f"spBv1.0/{spb_group_id}/DBIRTH/{node_id}/"
        await wait_until(
            lambda: any(t.startswith(expected_dbirth_prefix) for t in obs.topics()),
            timeout=10, interval=0.5,
            description=f"DBIRTH on {expected_dbirth_prefix}*",
        )

        # DDATA — flows from APScheduler scan jobs (report_on_scan=True)
        expected_ddata_prefix = f"spBv1.0/{spb_group_id}/DDATA/{node_id}/"
        await wait_until(
            lambda: any(t.startswith(expected_ddata_prefix) for t in obs.topics()),
            timeout=30, interval=1.0,
            description=f"DDATA on {expected_ddata_prefix}* (APScheduler scan data)",
        )

        topics = obs.topics()

        # Verify full topic structure correctness
        for topic in topics:
            parts = topic.split("/")
            assert parts[0] == "spBv1.0", f"Wrong SpB version prefix: {topic}"
            assert parts[1] == spb_group_id, \
                f"Topic group_id '{parts[1]}' != '{spb_group_id}' (case mismatch?): {topic}"
            assert parts[2] in ("NBIRTH","DBIRTH","NDATA","DDATA","NDEATH","DDEATH","NCMD","DCMD"), \
                f"Unknown SpB message type in: {topic}"
            assert parts[3] == node_id, \
                f"Topic node_id '{parts[3]}' != '{node_id}' in: {topic}"

        dbirth_devices = [t.split("/")[4] for t in topics if t.startswith(expected_dbirth_prefix)]
        assert "HVAC_UNIT_01" in dbirth_devices, \
            f"HVAC_UNIT_01 DBIRTH not found. Got: {dbirth_devices}"

    # ── Stage 4: Customer claim ───────────────────────────────────────────────
    claim = await cloud_claim(config, broker_key)
    assert claim.get("status") == "claimed", f"Claim failed: {claim}"
    assert claim.get("emqx_provisioned") is True

    async def _claimed():
        s = await edge_registration_status(config)
        return s.get("registration_state") == "claimed"

    await wait_until(_claimed, timeout=20,
                     description="state=claimed after customer claim")

    # Verify MQTT still flows after claim
    final_mqtt = await edge_mqtt_status(config)
    assert final_mqtt["mqtt_connected"] is True, \
        "Bridge disconnected after claim"
    assert final_mqtt.get("pending_count", 0) == 0, \
        f"Pending messages stuck after claim: {final_mqtt.get('pending_count')}"


# ── Supporting tests ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_services_healthy(config: IntegrationConfig):
    """Pre-flight: all services reachable and healthy."""
    async with _c(config) as c:
        for url, name in [
            (f"{config.edge_registration_url}/api/v1/health", "edge-registration"),
            (f"{config.edge_bridge_url}/api/v1/health", "edge-bridge"),
        ]:
            r = await c.get(url)
            assert r.status_code == 200, f"{name} health check failed: {r.status_code}"
            assert r.json().get("status") == "healthy", f"{name} not healthy: {r.json()}"

        # Cloud may report degraded if background workers have issues, but
        # it must respond to HTTP (the core API itself is functional)
        r = await c.get(f"{config.cloud_url}/api/v1/health")
        assert r.status_code == 200, f"cloud health check failed: {r.status_code}"
        assert r.json().get("status") in ("healthy", "degraded"), \
            f"cloud completely unhealthy: {r.json()}"


@pytest.mark.asyncio
async def test_emqx_acl_enforced(config: IntegrationConfig):
    """Verify EMQX rejects unauthorized connections after ACL enforcement enabled."""
    import paho.mqtt.client as mqtt
    import threading

    connected_rc = [None]
    event = threading.Event()

    def on_connect(c, u, f, rc):
        connected_rc[0] = rc
        event.set()

    try:
        client = mqtt.Client(
            client_id="test-unauth",
            callback_api_version=mqtt.CallbackAPIVersion.VERSION1,
        )
    except TypeError:
        client = mqtt.Client(client_id="test-unauth")

    client.username_pw_set("nonexistent-device", "wrong-password")
    client.on_connect = on_connect
    client.connect_async("localhost", 1883)
    client.loop_start()
    event.wait(timeout=5)
    client.loop_stop()
    client.disconnect()

    assert connected_rc[0] is not None, "No CONNACK received within 5s"
    assert connected_rc[0] != 0, \
        "EMQX accepted an unauthorized connection — ACLs not enforced"


@pytest.mark.asyncio
async def test_z_edge_reset_idempotent(config: IntegrationConfig):
    """Resetting twice should not error. Runs last — leaves device in pending."""
    r1 = await edge_reset(config)
    assert r1["reset"] is True
    await asyncio.sleep(1)
    r2 = await edge_reset(config)
    assert r2["reset"] is True
