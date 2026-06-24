# Custom Backend

A minimal skeleton showing what your own cloud backend needs to implement to work with `esio-edge-agent`.

The edge agent communicates over two channels:

| Channel | Protocol | Direction | Purpose |
|---|---|---|---|
| Control plane | ZMQ DEALER → ROUTER | bidirectional | Device enrollment, CONFIG_UPDATE |
| Data plane | MQTT (SparkPlug B) | edge → cloud | Tag data |

You can implement just the data plane (MQTT broker) for a read-only integration, or both channels for full device lifecycle management.

---

## Data plane only (simplest)

If you just want to consume SparkPlug B messages without managing device lifecycle, point the edge agent at any MQTT broker and subscribe:

```env
# .env
SPB_MQTT_HOST=your-broker.example.com
SPB_MQTT_PORT=1883
SPB_MQTT_AUTH_STRATEGY=username_password
```

```python
# consume.py — subscribe with any Paho client
import paho.mqtt.client as mqtt

def on_message(client, userdata, msg):
    # msg.topic: spBv1.0/{group_id}/{msg_type}/{node_id}[/{device_id}]
    # msg.payload: SparkPlug B protobuf (use esio-spb-builder or sparkplug_b_pb2 to decode)
    print(msg.topic, len(msg.payload), "bytes")

client = mqtt.Client()
client.username_pw_set("your-user", "your-pass")
client.on_message = on_message
client.connect("your-broker.example.com", 1883)
client.subscribe("spBv1.0/#", qos=1)
client.loop_forever()
```

---

## Full control plane + data plane

For device enrollment, provisioning, and CONFIG_UPDATE delivery, implement a ZMQ ROUTER endpoint.

### Control plane message format

All messages are JSON frames over ZMQ DEALER→ROUTER.

**REGISTER** (edge → cloud, on startup and after reset):
```json
{
  "mtype": "register",
  "topic": "services/registration/register",
  "payload": {
    "curve_public_key": "<base64 Curve25519 public key>",
    "firmware_version": "1.0.0",
    "software_version": "0.1.0",
    "platform": "linux",
    "spb_group_id": "Default"
  }
}
```

**REGISTER_ACK** (cloud → edge):
```json
{
  "mtype": "register_ack",
  "payload": {
    "broker_key": "<uuid>",
    "registration_state": "pending"
  }
}
```

**HEARTBEAT** (edge → cloud, every 30s):
```json
{
  "mtype": "heartbeat",
  "topic": "services/registration/heartbeat",
  "payload": { "broker_key": "<uuid>" }
}
```

**CONFIG_UPDATE** (cloud → edge, after provisioning):
```json
{
  "mtype": "config_update",
  "payload": {
    "spb_mqtt_host": "mqtt.your-backend.com",
    "spb_mqtt_port": 1883,
    "spb_mqtt_auth_strategy": "username_password",
    "spb_mqtt_username": "<broker_key>",
    "spb_mqtt_password": "<generated api_key>",
    "spb_group_id": "your-tenant.your-org",
    "spb_node_id": "<broker_key[:8]>",
    "registration_state": "registered"
  }
}
```

### Minimal ZMQ router (Python)

```python
# backend.py
import zmq
import json
import secrets

context = zmq.Context()
router = context.socket(zmq.ROUTER)
router.bind("tcp://*:5555")

devices = {}  # identity -> broker_key

while True:
    identity, _, raw = router.recv_multipart()
    msg = json.loads(raw)
    mtype = msg.get("mtype")

    if mtype == "register":
        broker_key = str(uuid.uuid4())
        devices[identity] = broker_key
        router.send_multipart([identity, b"", json.dumps({
            "mtype": "register_ack",
            "payload": {"broker_key": broker_key, "registration_state": "pending"}
        }).encode()])

    elif mtype == "heartbeat":
        pass  # track last_seen, send config_update when ready

    # After your provisioning logic, send CONFIG_UPDATE:
    # router.send_multipart([identity, b"", json.dumps({
    #     "mtype": "config_update",
    #     "payload": { ... }
    # }).encode()])
```

### Decoding SparkPlug B payloads

```bash
pip install esio-spb-builder
# or: pip install sparkplug-b
```

```python
from esio_spb_builder import SpBParser

parser = SpBParser()
metrics = parser.decode_payload(msg.payload)
for metric in metrics:
    print(metric.name, metric.value, metric.timestamp)
```

---

## Notes

- The Curve25519 key in REGISTER is the device's hardware identity. Store it — it's how you re-associate a device after a factory reset.
- `broker_key` is the MQTT username the edge uses. It's stable for the device's lifetime unless you explicitly rotate it.
- CONFIG_UPDATE is idempotent — you can re-send it to push new credentials or point the device at a different broker.
- The edge agent processes CONFIG_UPDATE messages received over ZMQ regardless of registration state, making remote reconfiguration always available as long as the ZMQ connection is up.
