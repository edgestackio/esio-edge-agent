# esio-edge-agent

Open-source edge software for collecting, buffering, and publishing industrial device data via [SparkPlug B](https://sparkplug.eclipse.org/). Built for Modbus, BACnet, and MQTT field devices — runs unattended on any Linux host or gateway hardware.

---

## What it does

An `esio-edge-agent` deployment sits on-site, close to your field devices. It:

1. **Collects** tag data from Modbus TCP, BACnet/IP, and local MQTT sources on a configurable scan schedule
2. **Buffers** messages locally in a SQLite FIFO and a DuckDB historian — data is never lost during cloud outages
3. **Publishes** structured SparkPlug B payloads (NBIRTH → DBIRTH → DDATA) to a cloud MQTT broker
4. **Enrolls** devices securely via a ZMQ control plane using Curve25519 key exchange
5. **Applies** configuration changes pushed from the cloud without a restart

```
┌─────────────────────────────────────────────────────┐
│                   esio-edge-agent                    │
│                                                      │
│  Field Devices          esio-edge-core               │
│  ┌───────────┐          ┌────────────────────────┐   │
│  │ Modbus/TCP│─────────▶│  · scan scheduler      │   │
│  │ BACnet/IP │─────────▶│  · protocol drivers    │   │
│  │ MQTT/IoT  │─────────▶│  · local historian     │   │
│  └───────────┘          │  · configuration DB    │   │
│                         └───────────┬────────────┘   │
│                                     │ SpB payloads    │
│                         ┌───────────▼────────────┐   │
│                         │   esio-spb-bridge       │   │
│                         │  · SparkPlug B MQTT     │   │
│                         │  · durable message FIFO │   │
│                         └───────────┬────────────┘   │
│                                     │                 │
│                         ┌───────────▼────────────┐   │
│                         │ esio-edge-registration  │   │
│                         │  · device enrollment    │   │
│                         │  · ZMQ control plane    │   │
│                         └───────────┬────────────┘   │
└─────────────────────────────────────│────────────────┘
                                      │
                          ┌───────────▼───────────┐
                          │     Cloud Backend      │
                          │                        │
                          │  EdgeStack Cloud  or   │
                          │  your own backend      │
                          └───────────────────────┘
```

---

## Services

| Service | Role | Port |
|---|---|---|
| `esio-edge-core` | Data collection, historian, scheduler, config | internal |
| `esio-spb-bridge` | SparkPlug B publisher, durable message queue | 8001 |
| `esio-edge-registration` | Device enrollment, ZMQ cloud control plane | 8002 |
| `esio-edge-cli` | Interactive configuration prompt | — |

---

## Quick start

**Requirements:** Docker + Docker Compose

```bash
git clone https://github.com/edgestackio/esio-edge-agent.git
cd esio-edge-agent
cp .env.example .env
docker compose up -d
```

This starts the full stack with the built-in HVAC simulator (Modbus + BACnet devices). Within 30 seconds, the edge agent is collecting temperature, humidity, and pressure readings and publishing SparkPlug B messages to a local Mosquitto broker.

Check it's running:
```bash
# Service health
curl http://localhost:8001/api/v1/health
curl http://localhost:8002/api/v1/health

# Registration state
curl http://localhost:8802/api/v1/cloud/status

# Open the interactive CLI
./bin/prompt.sh
```

> For production use, set `RUN_SEED=0` in your `.env` to skip the demo devices.

---

## Configuration

All configuration lives in `.env`. Copy `.env.example` to get started.

### Core settings

```env
# SparkPlug B group — identifies this edge location in topic paths
# Topics: spBv1.0/{SPB_GROUP_ID}/NBIRTH/{node_id}
SPB_GROUP_ID=Default

# Historian retention
HISTORIAN_RETENTION_DAYS=30

# Logging: "dev" (human-readable) or "json" (structured, for log aggregators)
LOG_FORMAT=dev
LOG_LEVEL=INFO
```

### Cloud backend connection

```env
# ZMQ control-plane proxy (cloud-side endpoint)
ZMQ_PROXY_HOST=localhost
ZMQ_PROXY_PORT=5555

# Curve25519 public key of your cloud proxy (empty = dev/insecure mode)
CURVE_SERVER_KEY=

# MQTT broker — set automatically via CONFIG_UPDATE when using EdgeStack Cloud
# Set manually when connecting to your own broker
SPB_MQTT_HOST=localhost
SPB_MQTT_PORT=1883

# Authentication: none | username_password | tls | tls_mutual
SPB_MQTT_AUTH_STRATEGY=none
```

### Protocol support

| Protocol | Driver | Notes |
|---|---|---|
| Modbus TCP | `modbus` | Holding registers, coils, input registers |
| BACnet/IP | `bacnet` | Analog/binary objects, priority arrays |
| Local MQTT | `iot` | Subscribe to field device topics |
| Mock | `mock` | Deterministic test data — useful for CI |

Drivers, channels, sources, and tags are configured via the CLI or REST API — no file editing required at runtime. See [examples/](examples/) for complete configurations.

---

## Works with EdgeStack Cloud

[EdgeStack Cloud](https://esiotest.com) is a managed platform that handles the cloud side of this architecture: MQTT broker provisioning, SparkPlug B normalization, a real-time data exchange, dashboards, and alerting.

**Getting started with EdgeStack Cloud:**

1. **Sign up** at [esiotest.com](https://esiotest.com) — free tier includes 3 devices
2. **Create an org** and note your `org_id`
3. **Configure your edge agent** — set `ZMQ_PROXY_HOST` and `CURVE_SERVER_KEY` from your account settings
4. **Start the agent** — it registers automatically and receives MQTT credentials via `CONFIG_UPDATE`
5. **Watch data flow** in the EdgeStack dashboard within minutes

```env
# .env when connecting to EdgeStack Cloud
ZMQ_PROXY_HOST=proxy.esiotest.com
ZMQ_PROXY_PORT=5555
CURVE_SERVER_KEY=<from your EdgeStack account settings>
SPB_GROUP_ID=<your-org-slug>

# MQTT credentials are pushed automatically after device registration —
# you do not need to set SPB_MQTT_* manually when using EdgeStack Cloud
```

The agent uses [Curve25519](https://libsodium.gitbook.io/doc/advanced/ed25519-curve25519) key exchange for enrollment — your edge device generates a keypair locally and the public key is registered with the cloud. No pre-shared secrets are embedded in firmware.

### Device lifecycle

```
Manufacturing / first boot
        │
        ▼
  REGISTER (Curve25519 pubkey → cloud)
        │
        ▼
  REGISTER_ACK (broker_key assigned)
        │
        ▼
  OEM associate + provision
  (credentials pushed via CONFIG_UPDATE)
        │
        ▼
  Edge connects to MQTT broker ──▶ data flows
        │
        ▼
  Customer claim (state → "claimed")
```

---

## Bring your own backend

`esio-edge-agent` works with any backend that speaks:

- **ZMQ ROUTER** for the control plane (REGISTER/heartbeat/CONFIG_UPDATE messages)
- **MQTT** for the data plane (SparkPlug B messages)

The control-plane protocol is JSON over ZMQ DEALER→ROUTER. See [`esio-edge-registration/src/app/services/registration_service.py`](esio-edge-registration/src/app/services/registration_service.py) for the message schema and lifecycle.

The data plane publishes standard SparkPlug B payloads using [esio-spb-builder](https://github.com/edgestackio/esio-spb-builder). Any SparkPlug B-compatible host application (Ignition, Chariot, or your own) can consume the messages.

See [`examples/custom-backend/`](examples/custom-backend/) for a minimal Python backend skeleton.

---

## Development

```bash
# Start with simulators (Modbus + BACnet demo devices included)
docker compose up -d

# Run integration tests (requires running stack)
ESIO_TEST_ORG_ID=<uuid> python -m pytest tests/integration/ -v

# Interactive CLI
./bin/prompt.sh

# Tail logs for all services
docker compose logs -f esio-edge-core esio-spb-bridge esio-edge-registration
```

### Project layout

```
esio-edge-agent/
├── esio-edge-core/          # Data collection, historian, scheduler
├── esio-edge-registration/  # ZMQ enrollment and cloud control plane
├── esio-spb-bridge/         # SparkPlug B MQTT publisher
├── esio-edge-cli/           # Interactive configuration prompt
├── examples/                # Ready-to-run configuration examples
├── tests/
│   └── integration/         # End-to-end commissioning tests
├── docker-compose.yml
└── .env.example
```

Each service is a standalone FastAPI application. See the service-level README for its own development setup.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Bug reports and protocol driver contributions are especially welcome.

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
