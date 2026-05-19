# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is the **esio-edge-environment** — a monorepo workspace for building, publishing, and deploying software that runs on the edge. The workspace contains multiple independent project repos that together form a complete edge data collection and reporting platform.

**Reference project** (do not modify, do not commit): `es-gateway/` — a complete, tested edge gateway that is the authoritative reference for all architecture and patterns. It is in `.gitignore`.

**Template** (read-only reference): `/Users/hank/Development/esio/esio-fastapi-template/` — the FastAPI project template all new esio services must follow.

**Cloud proxy** (to be built): `/Users/hank/Development/esio/esio-proxy` — cloud-side ZMQ ROUTER endpoint. Handles device registration, heartbeat tracking, WebSocket terminal bridge, and command routing. Does not exist yet.

**Shared SpB library**: `/Users/hank/Development/esio/esio-spb-builder` — shared Python library for constructing and parsing Sparkplug B protocol packets. Used by both `esio-spb-bridge` (edge) and `esio-protocol-handler` (cloud). Both sides read and write from the same library to guarantee packet compatibility.

---

## Planned Repo Structure

```
esio-edge-environment/
├── es-gateway/              # REFERENCE ONLY — .gitignored
├── esio-edge-core/          # Primary edge service (FastAPI)
├── esio-edge-registration/  # Sidecar 1: ZMQ control plane (config, CLI, registration)
└── esio-spb-bridge/         # Sidecar 2: SpB data plane (metrics, BIRTH/DEATH, NCMD/DCMD)
```

### esio-edge-core
The heart of the platform. No external network access — runs entirely within Docker alongside its sidecars.

Responsibilities:
- **Configuration management** — drivers, protocols, processors, channels, prototypes, sources, tags, alarms, deadbands
- **Device management** — lifecycle of field device connections via processor drivers
- **Scheduler** — interval-based data collection (scan rate) and cloud reporting (report rate)
- **Local historian** — pure time-series storage (DuckDB); no delivery tracking; retention policy is time-based
- **ReportService** — in-process EventBus subscriber; pushes measurement payloads to esio-spb-bridge's Docker-internal HTTP API for SpB publishing

### esio-edge-registration (sidecar) — Control plane
Connects to the cloud ZMQ proxy via ZeroMQ DEALER/ROUTER (outward-only). Handles:
- Edge node registration and heartbeat with `esio-proxy`
- Receiving configuration commands and CLI traffic from the cloud terminal
- Forwarding commands to `esio-edge-core` via Docker-internal HTTP API
- Returning responses through the ZMQ channel

### esio-spb-bridge (sidecar) — Data plane
A **bidirectional** Sparkplug B bridge between esio-edge-core and the cloud MQTT broker. Accepts all SpB messages from esio-edge-core as **fire-and-forget** and is solely responsible for ordered, durable delivery to the cloud.

**Outbound (edge → cloud) — fire-and-forget from esio-edge-core's perspective:**

All messages from esio-edge-core are appended immediately to the **PendingStore** (SQLite, FIFO by sequence number) and return 200. The caller never blocks on MQTT state.

| Endpoint | Message queued | Trigger |
|----------|---------------|---------|
| `POST /api/v1/birth/node` | `NBIRTH` | MQTT connect, major config change |
| `POST /api/v1/birth/device/{id}` | `DBIRTH` | Device added/updated, MQTT connect |
| `POST /api/v1/death/device/{id}` | `DDEATH` | Device removed, channel stopped |
| `POST /api/v1/publish` | `NDATA` / `DDATA` | Metric data from ReportService |

PendingStore drains **FIFO** (sequence ASC). SpB message ordering is a protocol requirement — BIRTH must precede DATA for each device. Records deleted only after confirmed QoS 1 MQTT ACK.

**On MQTT connect / reconnect:**
1. Fetch fresh `NBIRTH` from esio-edge-core (`GET /api/v1/birth/node`) — published immediately before queue drain
2. Drain PendingStore FIFO in sequence order
3. Accept and forward inbound NCMD/DCMD normally throughout — no hold, no state machine

**Inbound (cloud → edge):**
- Subscribes to SpB `NCMD`/`DCMD` topics on the cloud MQTT broker
- Forwards write commands to esio-edge-core via `POST /api/v1/processor/write` (Docker-internal)
- esio-edge-core handles validation naturally — if the device no longer exists it returns an error, which propagates back to the cloud as a failed command. No pre-validation needed.
- On successful write, esio-edge-core does write+readback → `WRITE_VERIFIED` event → `ReportService` → `POST /api/v1/publish` back to bridge → queued as DDATA → delivered FIFO

**State:** connected / disconnected only. No DRAINING/LIVE distinction — inbound commands are always forwarded immediately; esio-edge-core is the authority on whether a command is valid.

The cloud-side SpB consumer is `esio-protocol-handler` in `/Users/hank/Development/esio/`.

**SpB packet construction uses `esio-spb-builder`** — published to PyPI. Both esio-spb-bridge (edge) and esio-protocol-handler (cloud) depend on this package. All NBIRTH, DBIRTH, NDATA, DDATA, NCMD, DCMD payload construction and parsing goes through `esio-spb-builder` — never raw protobuf calls directly. Add to `pyproject.toml` for esio-spb-bridge as a standard dependency:

```toml
dependencies = [
    "esio-spb-builder",
    ...
]
```

---

## FastAPI Application Structure

All projects follow the `esio-fastapi-template` layout exactly. Do not deviate from this structure.

```
src/
├── main.py               # CLI entry: --recreate, --migrate, --host, --port
└── app/
    ├── api.py            # FastAPI composition root — middleware stack + router registration
    ├── depends.py        # Application-level DI (services, selectors, context extractors)
    ├── core/
    │   ├── config.py     # ALL env vars here via pydantic-settings Settings class
    │   ├── depends.py    # Core infrastructure DI (Redis, DB session factory)
    │   ├── db/           # AsyncDBSessionFactory, SyncDBSessionFactory, migrations
    │   └── middleware/   # CORS, exceptions, timing, session, correlation, tenant, user, timezone
    ├── models/
    │   ├── entity_models.py   # SQLModel ORM tables
    │   ├── view_models.py     # Pydantic request/response schemas
    │   └── transformers/      # entity↔view conversion + UTC↔client-timezone
    ├── routes/           # One file per domain; thin adapters only
    └── services/         # All business logic; injected, never instantiated directly
```

**Middleware stack** (added in api.py, outermost first, executes outermost first for requests):
CORS → ExceptionCatching → ProcessTiming → Session → Correlation → Tenant → User → Timezone

---

## Configuration Domain Model

Six entity types, field names taken directly from `es-gateway/esgw/services/config/config_model.py` — the authoritative reference. SQLModel entities in esio-edge-core must match these field names exactly.

### NodeSettings — Singleton Runtime Configuration

`NodeSettings` is a singleton SQLModel entity (always `id=1`) stored in SQLite. It holds every operational parameter an operator might need to change without redeploying. **Env vars are the bootstrap seed only** — after first boot, SQLite is authoritative and env vars are never read again for these values.

**Bootstrap rule**: on startup, if no `NodeSettings` row exists, create one from env var values and hardcoded defaults.

```python
class NodeSettings(SQLModel, table=True):
    id: int = Field(default=1, primary_key=True)  # singleton — always one row

    # Cloud MQTT broker (esio-spb-bridge data plane)
    spb_mqtt_host: str = Field(default="localhost")
    spb_mqtt_port: int = Field(default=1883)
    spb_mqtt_auth_strategy: str = Field(default="none")
    # strategies: 'none' | 'username_password' | 'tls' | 'tls_mutual'
    spb_mqtt_username: Optional[str] = Field(default=None)
    spb_mqtt_password: Optional[str] = Field(default=None)  # see security note
    spb_mqtt_tls_ca_cert: Optional[str] = Field(default=None)    # PEM string
    spb_mqtt_tls_client_cert: Optional[str] = Field(default=None) # PEM string
    spb_mqtt_tls_client_key: Optional[str] = Field(default=None)  # PEM string

    # ZMQ proxy (esio-edge-registration control plane)
    zmq_proxy_host: str = Field(default="localhost")
    zmq_proxy_port: int = Field(default=5555)

    # SpB node identity — spb_node_id assigned by cloud in REGISTER_ACK, stored here
    # spb_group_id is NOT here — it is SPB_GROUP_ID env var, set by OEM at install (static)

    # Historian
    historian_retention_days: int = Field(default=30)

    # Device identity — set by cloud via REGISTER_ACK / CONFIG_UPDATE, never by operator
    curve_public_key: str = Field(default="")         # base64 Curve25519 public key
    broker_key: Optional[str] = Field(default=None)   # cloud-generated UUID (REGISTER_ACK)
    spb_node_id: Optional[str] = Field(default=None)  # cloud-assigned SpB node ID (REGISTER_ACK)
    unit_id: Optional[str] = Field(default=None)      # equipment UUID (CONFIG_UPDATE)
    # group_id → SPB_GROUP_ID env var (static, set by OEM at install, NOT in NodeSettings)

    # Registration state machine
    registration_state: str = Field(default="unregistered")
    # values: 'unregistered' | 'pending' | 'registered' | 'claimed'
    registered_at: Optional[datetime] = Field(default=None)
    claimed_at: Optional[datetime] = Field(default=None)
```

**Security note**: `spb_mqtt_password` and TLS key fields are sensitive. Do not log them. Encryption at rest is a future hardening task — for Phase 1, store plaintext and control access via Docker network boundary.

**Settings API** on esio-edge-core:
```
GET  /api/v1/settings          → full NodeSettings (mask sensitive fields in response)
PATCH /api/v1/settings         → update fields; publish SETTINGS_UPDATED{changed_keys:[...]}
```

**CLI commands** (via cloud terminal):
```
config settings show
config settings set spb_mqtt_host mqtt.example.com
config settings set spb_mqtt_port 8883
config settings set spb_mqtt_auth_strategy tls_mutual
config settings set historian_retention_days 60
```

**Cross-container reload**: when MQTT connection settings change, `SettingsService` calls `POST /api/v1/settings/reload` on esio-spb-bridge (Docker-internal). The bridge re-fetches `GET /api/v1/settings` from esio-edge-core and reconnects to the MQTT broker with the new config. The same pattern applies to esio-edge-registration when ZMQ proxy settings change.

**`SETTINGS_UPDATED` payload**:
```python
{"changed_keys": ["spb_mqtt_host", "spb_mqtt_port"]}
```
Subscribers use `changed_keys` to decide whether action is needed — `HistorianService` only reacts to `historian_retention_days`; the bridge reload is triggered by an explicit HTTP call from `SettingsService`, not by the EventBus (since the bridge is out-of-process).

**esio-spb-bridge startup**: fetches `GET /api/v1/settings` from esio-edge-core on boot to get MQTT connection parameters. Does not read its own env vars for MQTT config.

---

### Configuration Entities

| Entity | Fields |
|--------|--------|
| `Driver` | `name`\*, `alias`, `title`, `parameters: Dict[str,str]` |
| `Protocol` | `name`\*, `alias`, `title`, `parameters: Dict[str,str]` |
| `Processor` | `name`\*, `module`, `classname`, `alias`, `title`, `parameters: Dict[str,str]` |
| `Channel` | `name`\*, `enabled: bool`, `alias`, `title`, `driver`, `protocol`, `processor`, `parameters: Dict[str,str]` |
| `Prototype` | `name`\*, `alias`, `title`, `parameters: Dict[str,str]`, `channel`, `tags: List[Tag]` |
| `Source` | `name`\*, `enabled: bool`, `alias`, `title`, `realName`, `parameters: Dict[str,str]`, `prototype`, `channel`, `tags: List[Tag]` |

\* required field

**Tag** (child of Source or Prototype):

| Field | Type | Notes |
|-------|------|-------|
| `id` | int | SQLite auto-increment — doubles as SpB alias (stable, persisted) |
| `key` | str (UUID) | Unique identifier across system |
| `name` | str | Required |
| `alias` | str | Human-readable alias |
| `title` | str | Display name |
| `type` | str | Data type: `32float`, `int32`, `bool`, etc. |
| `address` | str | Protocol address (Modbus register, MQTT topic, etc.) |
| `engunit` | str | Engineering unit: `F`, `psi`, `in`, etc. |
| `defaultValue` | str | Used in BIRTH if tag has never been read |
| `scanRate` | int | Milliseconds |
| `reportRate` | int | Milliseconds |
| `isReadonly` | bool | |
| `isWriteonly` | bool | |
| `lastCollected` | int | Epoch timestamp ms — updated on each successful read |
| `spb_alias` | int | SpB numeric alias — same as `id`; stored explicitly for clarity |
| `parameters` | Dict[str,str] | |
| `alarms` | List[Alarm] | |
| `deadband` | Deadband | |
| `source` | str | Back-reference to Source.name |

**SpB alias management**: The tag's SQLite `id` (auto-increment integer) is used as the SpB numeric alias. It is persisted with the tag entity, stable across restarts, and never reassigned. BIRTH messages use `id` as the alias; NDATA/DDATA use `id` instead of the full metric name string.

**Alarm** fields: `name`, `source`, `tag`, `type` (default `'simple'`), `operator`, `value`, `duration: int`, `units` (default `'minutes'`), `limit: int`, `pre: Precondition`, `explanation`, `parameters: Dict[str,str]`

**Deadband** fields: `type` (`'absolute'` or `'percentage'`), `value`, `explanation`, `parameters: Dict[str,str]`

**Precondition** fields: `source`, `tag_name`, `source_name`, `tag_type`, `type`, `operator`, `value`, `duration: int`, `units`, `limit: int`, `explanation`

**Deadband filtering** lives in `esio-edge-core`. `ReportService` applies deadband logic per tag before calling `POST /api/v1/publish` on esio-spb-bridge. The bridge receives only values that passed the deadband check.

---

## Processor (Driver) Pattern

Processors are field device adapters modeled after Linux kernel drivers. The formal interface (from `es-gateway/esgw/processors/processor.py`):

| Operation | Signature | Description |
|-----------|-----------|-------------|
| `open` | `open(parameters: dict)` | Initialize connection using channel/driver/protocol config |
| `close` | `close()` | Tear down connection gracefully |
| `shutdown` | `shutdown()` | Final teardown (called after close) |
| `read` | `read(tags: list) -> list` | Pull current values; populates `measurements` on each tag |
| `write` | `write(tags: list) -> list` | Push values to device |
| `control` | `control(parameters: dict)` | Runtime control (e.g., modify ranges, recalibrate) |

**Tag measurement structure** populated by `read()`:
```python
tag['measurements'] = [{
    'raw': value,       # Raw device value
    'cooked': value,    # Scaled/converted value
    'collected': int,   # Unix timestamp in ms
    'quality': float,   # 0.0–1.0 quality indicator
    'text': str         # Optional text representation
}]
tag['errors'] = []      # Error strings if read failed
```

**Tested processor implementations in es-gateway** (reference):
- `processors/mock_processor.py` — random value generation between min/max, supports runtime control
- `processors/modbus_processor.py` — `ModbusTCPProcessor` and `ModbusSerialProcessor` via pymodbus
- `processors/iot_processor.py` — `SimpleIoTProcessor` and `JSONIoTProcessor` via MQTT (paho); buffers incoming values in a `deque(maxlen=300)`

**ProcessorFactory** — dynamic instantiation via `importlib`; maps type name → `{module, classname, options}`. Processors are selected at runtime from configuration; swapping a driver does not require a service restart.

**ThreadedProcessorDelegate** — wraps each Processor in a daemon Thread with its own ZMQ service loop handling `/pull`, `/push`, `/control` requests.

**Blocking I/O**: `processor.read()` and `processor.write()` are synchronous blocking calls (Modbus, Serial). Call them via `asyncio.to_thread(processor.read, tags)` inside `ProcessorService` event handlers — never directly on the asyncio event loop.

---

## Scheduler Pattern

`BasicCommandScheduler` (reference: `es-gateway/esgw/services/scheduler/`) drives all data collection:

- **Scan jobs** — execute `processor/pull` every N seconds (per source `scanRate`)
- **Report jobs** — execute `database/report_actuals` harmonized to the clock (e.g., every 5 min at :00, :05, :10, …)
- **Maintenance jobs** — hello every 5 min, status every 15 sec

In `esio-edge-core`, APScheduler (already in the FastAPI template) replaces the `schedule` library. The scan and report cadences are read from metadata at startup and whenever configuration changes.

### High-Volume / Millisecond-Rate Hardware

APScheduler is not suited for sub-second scheduling; even 1-second intervals may be too coarse for devices that must be sampled at millisecond rates. These cases exist but are not the default scenario.

**Default target**: second or sub-second scan rates (e.g., 1–10 s) — handled natively by APScheduler.

**Millisecond-rate devices**: handled by a dedicated processor that owns its own background thread/process. The background thread samples the device at the required rate and buffers readings internally. APScheduler then calls the processor's `read()` at a normal interval (e.g., every second), which drains the buffer and returns the accumulated measurements in a single call. From the scheduler and historian's perspective, this is identical to any other processor — the high-frequency complexity is fully encapsulated.

This class of processor is referred to as a **HighVolumeProcessor** (naming convention: `HighVolume<Protocol>Processor`). Key implementation notes:
- The internal buffer must be thread-safe (e.g., `collections.deque` with `maxlen` set to cap memory)
- `open()` starts the background sampling thread; `close()` / `shutdown()` stops it
- `read()` drains the buffer and returns all accumulated measurements since the last call — the historian must handle batches of measurements per tag, not just one
- Buffer depth and sampling rate are configured via `parameters` on the channel, not hardcoded
- Load testing is required: a 1 kHz device produces ~1,000 readings/second; at a 1-second drain interval the historian write call receives a batch of ~1,000 measurements per tag

The IoT processor (`iot_processor.py`) in es-gateway already demonstrates this exact pattern: MQTT messages arrive asynchronously, buffered in `deque(maxlen=300)`, and drained on each `read()` call.

---

## Internal Event Bus

`esio-edge-core` uses a lightweight asyncio-native event bus as the **single integration point** between all internal services. Services never call each other directly. APScheduler never calls services directly. Every cross-service action is expressed as a published event and a subscriber reaction.

This eliminates the "multiple methods" problem: whether reporting is triggered by a completed scan or a scheduled timer, the `ReportService` subscribes to both event types and handles them identically. A source configured for both scan-reporting and scheduled-reporting requires no special logic — it simply produces events on both paths.

### Event Topics

Topics are string constants defined in `app/core/events.py`:

| Topic | Publisher | Subscribers | Reaction |
|-------|-----------|-------------|----------|
| `SCAN_REQUESTED` | APScheduler (scan interval) | ProcessorService | Run `processor.read()` |
| `DATA_COLLECTED` | ProcessorService (after scan read) | HistorianService, AlarmService, ReportService* | Write / evaluate / report |
| `REPORT_REQUESTED` | APScheduler (report interval) | ReportService* | Read historian batch + forward |
| `WRITE_VERIFIED` | ProcessorService (after write+readback) | HistorianService, AlarmService, ReportService | Write confirmed values / evaluate alarms / publish immediately — **no schedule check** |
| `ALARM_TRIGGERED` | AlarmService | HistorianService, NotificationService | Write alarm record / notify |
| `METADATA_UPDATED` | Config API routes | AlarmService, ReportService | Reload cached entity config |
| `SCHEDULE_UPDATED` | Config API routes | SchedulerService | Remove + re-add APScheduler job for affected source |
| `CHANNEL_UPDATED` | Config API routes | ProcessorService | Stop delegate, re-open with new config |
| `SETTINGS_UPDATED` | Settings API routes | HistorianService (+ any future settings consumers) | Reload cached setting values from SQLite |

*`ReportService` subscribes to `DATA_COLLECTED` only for sources configured with `report_on_scan: true`. It always subscribes to `REPORT_REQUESTED`. Same handler for both. It **always** subscribes to `WRITE_VERIFIED` unconditionally — schedule configuration is irrelevant for write-verify cycles.

### Config API as Publisher

The HTTP configuration routes (source, tag, channel, alarm, schedule endpoints) are event publishers. After persisting a change via the service layer, the route publishes the appropriate event — it never calls ProcessorService, SchedulerService, or AlarmService directly. This keeps the config API decoupled from the operational services that react to changes.

Configuration changes arrive via the published HTTP API accessible to sidecar services within the Docker stack (e.g., `esio-edge-registration` proxying a command from the cloud terminal). The same API, the same events, the same reactions — regardless of whether the change originated from a local tool or a cloud command.

### Event Payload Conventions

`METADATA_UPDATED` payload:
```python
{"entity_type": "source"|"tag"|"alarm"|"deadband"|"prototype", "action": "created"|"updated"|"deleted", "entity_id": str}
```

`SCHEDULE_UPDATED` payload:
```python
{"source_id": str, "scan_rate": int, "report_rate": int, "report_on_scan": bool}
```

`CHANNEL_UPDATED` payload:
```python
{"channel_id": str, "action": "created"|"updated"|"deleted"|"started"|"stopped"}
```

Subscribers use `entity_type` and `action` to decide whether a given event requires action — coarse-grained cache invalidation (reload all) is acceptable initially; fine-grained invalidation can be optimised per subscriber later.

### Startup Sequence (api.py lifespan)

Order matters — config must be loaded before processors start, subscribers registered before events fire, startup events sent before the scheduler begins ticking:

```
1. EventBus instantiate → register as singleton in depends.py
2. Bootstrap NodeSettings → if no row in SQLite, create from env var defaults
3. ProcessorFactory → register all processor types (mock, modbus_tcp, modbus_serial, iot)
4. Load SQLite config → open all enabled channels → populate ProcessorList
5. Register all EventBus subscribers:
       HistorianService, AlarmService, ReportService,
       BirthNotificationService, SchedulerService
6. Fire startup events (after subscribers ready, before scheduler):
       → POST /api/v1/birth/node on esio-spb-bridge  (NBIRTH for all devices)
       → POST /api/v1/birth/device/{id} for each enabled source (DBIRTH per device)
       → Publish METADATA_UPDATED for each entity type (caches warm)
       → Publish SETTINGS_UPDATED (services load from SQLite, not env vars)
7. APScheduler start → create scan + report jobs from loaded config
8. FastAPI begins accepting HTTP requests
```

Startup events in step 5 ensure the bridge's PendingStore has BIRTH messages queued before any DATA messages arrive from the first scan cycle.

### APScheduler's Role

APScheduler is a **publisher only** — it fires events at configured intervals and does nothing else. It never calls a service directly. The scan interval and report interval are independent; both result in events.

### EventBus Implementation

A singleton registered in `core/depends.py`, subscribers registered at startup in `api.py` lifespan:

```python
class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[Callable]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Callable[[dict], Awaitable[None]]) -> None:
        self._subscribers[topic].append(handler)

    async def publish(self, topic: str, payload: dict) -> None:
        for handler in self._subscribers[topic]:
            asyncio.create_task(handler(payload))
```

`create_task` keeps publishing non-blocking — the scan job fires `DATA_COLLECTED` and returns immediately while historian, alarm, and report services handle it concurrently. This also means high-volume scan rates do not back-pressure the scan loop itself.

### Cross-Container Delivery

The EventBus is strictly intra-process. Cross-container delivery uses Docker-internal HTTP calls — esio-edge-core calls esio-spb-bridge's endpoints, and the bridge calls esio-edge-core's endpoints. All calls are fire-and-forget from the caller's perspective; the bridge's PendingStore (FIFO, sequence-ordered) absorbs the data and handles delivery independently.

This keeps the EventBus boundary clean: `ReportService` and `BirthNotificationService` are the last in-process subscribers; everything beyond the Docker network boundary is the bridge's concern.

---

## Internal Messaging — ZeroMQ Backbone

`es-gateway` uses ZeroMQ for all inter-service communication (not MQTT). Three patterns run as ThreadDevice proxies:

| Pattern | Ports (FE/BE) | Use |
|---------|--------------|-----|
| REQ/REP | 6011 / 6012 | Synchronous RPC — service-to-service calls |
| PUB/SUB | 6021 / 6022 | Async events — config changes, post-write events |
| PUSH/PULL | 6031 / 6032 | Task queues — async long-running operations (cloud upload, alarm evaluation) |

**In `esio-edge-core` this internal bus is replaced by FastAPI's DI and APScheduler** — services call each other as injected Python objects, not over the network. ZMQ is retained as a reference for understanding how subscriptions wire together, but is not part of the FastAPI implementation.

ZMQ env vars (reference, for running es-gateway locally): `ZMQ_BASE_ADDRESS`, `ZMQ_REQREP_FEPORT/BEPORT`, `ZMQ_PUBSUB_FEPORT/BEPORT`, `ZMQ_PUSHPULL_FEPORT/BEPORT`, `ZMQ_MESSAGE_TIMEOUT` (0.3s), `ZMQ_MESSAGE_RETRIES` (5).

---

## Two Communication Planes

There are two completely independent communication paths between the edge and cloud. They never share a channel.

| Plane | Protocol | Edge sidecar | Cloud endpoint | Purpose |
|-------|----------|-------------|----------------|---------|
| **Control** | ZeroMQ DEALER/ROUTER + CurveZMQ | esio-edge-registration | esio-proxy (../esio) | Config, CLI, registration, health |
| **Data** | Sparkplug B over MQTT | esio-spb-bridge | esio-protocol-handler (../esio) | Metric publishing, device control (NCMD/DCMD) |

Neither sidecar knows about the other. esio-edge-core knows about neither — it speaks only to its sidecars over the Docker-internal network.

### Internal HTTP — Docker Network

| Caller | Target | Endpoint | When |
|--------|--------|----------|------|
| esio-edge-registration | esio-edge-core | Config CRUD, health, processor control | On CLI command receipt |
| esio-spb-bridge | esio-edge-core | `GET /api/v1/settings` | On bridge startup; on settings reload |
| esio-spb-bridge | esio-edge-core | `GET /api/v1/birth/node` | On MQTT connect, REBIRTH NCMD |
| esio-spb-bridge | esio-edge-core | `POST /api/v1/processor/write` | On DCMD receipt |
| esio-edge-core | esio-spb-bridge | `POST /api/v1/publish` | ReportService: DATA_COLLECTED / REPORT_REQUESTED / WRITE_VERIFIED |
| esio-edge-core | esio-spb-bridge | `POST /api/v1/birth/device/{id}` | BirthNotificationService: device added/updated |
| esio-edge-core | esio-spb-bridge | `POST /api/v1/death/device/{id}` | BirthNotificationService: device removed/channel stopped |
| esio-edge-core | esio-spb-bridge | `POST /api/v1/settings/reload` | SettingsService: MQTT/auth settings changed |
| esio-edge-core | esio-edge-registration | `POST /api/v1/settings/reload` | SettingsService: ZMQ proxy settings changed |

---

## Commissioning

Commissioning is the process of cryptographically identifying an edge device, associating it with a physical equipment unit, and distributing cloud connection credentials — all through the ZMQ control plane with no manual credential entry at the device.

### The Two Identities

| Identity | Origin | Identifies | Stored |
|----------|--------|-----------|--------|
| **Broker Key** | Cloud — generated at first Curve connection | The edge *software* instance | NodeSettings (received in REGISTER_ACK) |
| **Unit ID** | Cloud — OEM or customer via UI | The physical *equipment* | Cloud platform → pushed to edge via CONFIG_UPDATE |

The Curve25519 public key generated on first boot **is** the edge's cryptographic identity. The cloud creates the `broker_key` UUID when it first sees that public key via the ZAP handshake — the edge does not generate or propose a broker_key.

### `group_id` — Static Install-Time Config

`group_id` is **not** in `NodeSettings`. It is set at deployment time by the OEM as an env var (`SPB_GROUP_ID`) and never changes at runtime. It identifies the OEM organisation in EdgeStack — multiple OEMs register devices against the same freemium ZMQ ROUTER, and `group_id` tells the cloud which OEM's pending queue a new device belongs to. It is also the SpB group identifier used in MQTT topic structure: `spBv1.0/{group_id}/NBIRTH/{node_id}`.

Because `group_id` identifies the OEM (not a device or a setting), CLI operators must never be able to change it. It lives in `config.py` as a standard env-var-backed setting, not in `NodeSettings`.

### Lifecycle Stages

**Stage 1 — Manufacturing / Test Phase**

```
1. Edge software installs on hardware; OEM sets SPB_GROUP_ID in .env
2. First boot → generate Curve25519 keypair
     private key → protected file at CURVE_KEY_PATH (never leaves device)
     public key  → NodeSettings.curve_public_key
3. Edge connects to EdgeStack freemium ZMQ ROUTER
     Curve ZAP handshake: cloud sees { curve_public_key, group_id }
4. Edge sends REGISTER:
     { firmware_version, software_version, platform }
     (curve_public_key and group_id already known from ZAP — not repeated)
5. Cloud: new curve_public_key → creates pending record in OEM's group queue:
     { curve_public_key, group_id, broker_key: "<cloud-generated-uuid>", state: "pending" }
6. Cloud responds REGISTER_ACK:
     { broker_key, spb_node_id: "<cloud-assigned>", state: "pending" }
7. Edge stores broker_key + spb_node_id in NodeSettings → state: PENDING
8. Physical unit is labelled with serial number
9. OEM technician (or MES batch) enters serial → broker_key in EdgeStack cloud UI
     → device moves to REGISTERED in cloud; CONFIG_UPDATE sent to edge
10. Device ships — identity established without serial number exchange over the wire
```

**Stage 2 — Customer Claim**

```
1. Customer scans QR code on device (encodes unit_id)
2. Cloud associates unit_id → customer org_id
3. Device powers on, ZMQ connect → cloud recognises curve_public_key
4. Cloud sends CONFIG_UPDATE with org-specific settings
5. NodeSettings updated → state: CLAIMED
   Zero manual steps at the edge
```

**Stage 3 — Service Upgrade (Freemium → Dedicated EMQX)**

```
1. Customer upgrades tier
2. Cloud provisions dedicated EMQX, issues device-specific TLS client cert
3. Cloud sends CONFIG_UPDATE via ZMQ:
     { spb_mqtt_host, spb_mqtt_port, spb_mqtt_auth_strategy: "tls_mutual",
       spb_mqtt_tls_ca_cert, spb_mqtt_tls_client_cert, spb_mqtt_tls_client_key }
4. esio-edge-registration calls PATCH /api/v1/settings on esio-edge-core
5. SettingsService calls POST /api/v1/settings/reload on esio-spb-bridge
6. Bridge reconnects to dedicated EMQX — zero manual steps
```

### Registration State Machine

```
UNREGISTERED
    │  first boot → Curve keypair generated → REGISTER sent
    ▼
PENDING          ← broker_key assigned, no unit_id yet
    │  OEM associates hardware_id → unit_id in cloud
    │  CONFIG_UPDATE{unit_id} received
    ▼
REGISTERED       ← fully identified, freemium MQTT active
    │  customer claims device in cloud UI
    │  CONFIG_UPDATE{org_id, ...} received
    ▼
CLAIMED          ← steady state, SpB publishing active
    │
    │  service upgrade → CONFIG_UPDATE{new MQTT creds}
    │  state stays CLAIMED — connection changes, identity does not
```

### What CurveZMQ Handles Automatically

- **Device authentication** — edge proves it holds the private key without transmitting it
- **Transport encryption** — all ZMQ traffic encrypted in both directions
- **Mutual authentication** — cloud's known public key is embedded at install time; both sides verified

What the application layer adds on top (via REGISTER / REGISTER_ACK / CONFIG_UPDATE messages):
- Assigning `broker_key` and `unit_id`
- Distributing MQTT credentials per tier
- Associating device with customer org

### OEM Automation

If the OEM integrates their MES with the EdgeStack API, the QA step is fully automated — the association call fires automatically when the device passes test. Devices leave the factory in `REGISTERED` state. Customer claim is a simple ownership transfer in the cloud UI, not a commissioning step.

### NodeSettings — Commissioning Fields

Added to the `NodeSettings` singleton. All commissioning fields are set by the cloud (via REGISTER_ACK or CONFIG_UPDATE), never by the operator:

```python
# Device identity — set once by cloud, never changed by operator or CLI
curve_public_key: str            # base64 Curve25519 public key — permanent device identity
broker_key: Optional[str]        # cloud-generated UUID, received in REGISTER_ACK
spb_node_id: Optional[str]       # cloud-assigned SpB node ID, received in REGISTER_ACK
unit_id: Optional[str]           # equipment UUID, received via CONFIG_UPDATE
# Note: group_id is NOT here — it is a static env var (SPB_GROUP_ID) set by OEM at install

# Registration state — updated by commissioning flow
registration_state: str = Field(default="unregistered")
# values: 'unregistered' | 'pending' | 'registered' | 'claimed'
registered_at: Optional[datetime]
claimed_at: Optional[datetime]
```

The Curve private key is **not** in `NodeSettings` — it lives in a protected file at `CURVE_KEY_PATH` env var path. `NodeSettings.curve_public_key` holds the public half for reference.

### EMQX on EdgeStack

EdgeStack uses EMQX as the cloud MQTT broker. Details in `/Users/hank/Development/esio/`. Two tiers:

- **Freemium** — shared EMQX instance. All unregistered/pending/registered devices connect here. Credentials distributed in REGISTER_ACK.
- **Dedicated** — per-customer EMQX instance provisioned on upgrade. Device-specific TLS mutual auth certs issued and pushed via ZMQ CONFIG_UPDATE.

The edge never knows which tier it is on — it only knows its current MQTT connection settings in `NodeSettings`. The cloud manages the tier transition entirely.

---

## Data Flow: Reading Tags

**Scan cycle** (APScheduler → EventBus → ProcessorService):
1. APScheduler fires `SCAN_REQUESTED` → EventBus
2. `ProcessorService` calls `processor.read(tags)` → `measurements` populated
3. `ProcessorService` publishes `DATA_COLLECTED` → EventBus
4. `HistorianService` writes to DuckDB (pure time-series)
5. `AlarmService` evaluates conditions → publishes `ALARM_TRIGGERED` if triggered
6. `ReportService` (when `report_on_scan: true`) calls `POST /api/v1/publish` on esio-spb-bridge → appended to PendingStore (FIFO) → delivered as SpB `DDATA`

**Scheduled report cycle** (APScheduler → EventBus → ReportService):
- APScheduler fires `REPORT_REQUESTED` → `ReportService` reads from historian → `POST /api/v1/publish` → same PendingStore path

**Alarm publish:**
- `NotificationService` subscribes to `ALARM_TRIGGERED` → calls `POST /api/v1/publish` with alarm payload formatted as SpB metric → PendingStore → DDATA to cloud

**Write-verify-publish cycle** (inbound NCMD/DCMD from cloud):
1. esio-spb-bridge receives SpB `NCMD`/`DCMD` from cloud MQTT broker
2. Calls `POST /api/v1/processor/write` on esio-edge-core — returns immediately
3. `ProcessorService` calls `processor.write(tags)` → physical device
4. `ProcessorService` immediately calls `processor.read(tags)` — readback confirms actual device state
5. Publishes `WRITE_VERIFIED` → EventBus
6. `HistorianService` writes confirmed values to DuckDB
7. `AlarmService` evaluates conditions against confirmed values
8. `ReportService` calls `POST /api/v1/publish` — **unconditional, no schedule check**
9. esio-spb-bridge appends to PendingStore → delivers as SpB `DDATA` FIFO

If the device no longer exists, step 2 returns an error → esio-spb-bridge propagates the error back to the cloud. No pre-validation needed — esio-edge-core is the authority.

Field devices have no transactional system. The readback is the only confirmation the write took effect. This cycle is unconditional regardless of any schedule configuration.

**BIRTH/DEATH flow:**

| Trigger | esio-edge-core calls | Bridge action |
|---------|---------------------|---------------|
| MQTT connect | (bridge calls `GET /birth/node`) | Fetches, publishes NBIRTH immediately, then drains PendingStore FIFO |
| Device added | `POST /birth/device/{id}` | Appends DBIRTH to PendingStore |
| Device removed | `POST /death/device/{id}` | Appends DDEATH to PendingStore |
| REBIRTH NCMD received | (bridge calls `GET /birth/node`) | Fetches, publishes fresh NBIRTH + DBIRTH per device |
| MQTT disconnect | (automatic) | NDEATH published by broker as last will |

---

## Historian / Local Storage

The local historian uses **DuckDB** — an embedded, columnar, analytical database. No separate server process, no network port, single file on disk. This is the right choice for field deployment where minimizing operational surface area matters.

### Two-Database Split

| Store | Database | Access |
|-------|----------|--------|
| Configuration entities (sources, tags, channels, alarms, prototypes) | SQLite via SQLModel | ORM + Alembic migrations |
| Historian (measurements, alarm events, notifications) | DuckDB directly | `duckdb` Python package, no ORM |

The historian is a specialized append + query component. SQLModel adds nothing here — the historian service uses `duckdb` directly.

### Why DuckDB

- **Columnar storage** — range queries (`WHERE collected BETWEEN t1 AND t2`), time-window aggregations (min/max/avg over report periods), and retention sweeps are the historian's primary read patterns. These are DuckDB's strongest workloads.
- **Write pattern fit** — batch inserts every scan cycle (1s–60s). Not a streaming ingestion system, but batched inserts at scan-rate intervals are well within its design envelope.
- **Embedded** — InfluxDB (used in es-gateway) and TimescaleDB both require separate server processes. DuckDB does not.
- **Rust-ready** — `duckdb-rs` crate mirrors the Python API closely. Same schema, same file, same queries in Phase 2. The historian file persists through the language transition with no data migration.

### Schema

The historian is pure time-series — no delivery tracking. Delivery state lives in the reporter's PendingStore.

```sql
CREATE TABLE measurements (
    id        UUID DEFAULT gen_random_uuid(),
    source_id VARCHAR NOT NULL,
    tag_id    VARCHAR NOT NULL,
    tag_name  VARCHAR NOT NULL,
    collected TIMESTAMPTZ NOT NULL,
    raw       DOUBLE,
    cooked    DOUBLE,
    quality   DOUBLE,
    text      VARCHAR
);

CREATE TABLE alarm_events (
    id         UUID DEFAULT gen_random_uuid(),
    source_id  VARCHAR NOT NULL,
    tag_name   VARCHAR NOT NULL,
    alarm_name VARCHAR NOT NULL,
    state      VARCHAR NOT NULL,   -- 'triggered' | 'cleared'
    collected  TIMESTAMPTZ NOT NULL
);
```

Retention is time-based — delete records older than N days. Default: **30 days** via `NodeSettings.historian_retention_days` (seeded from `HISTORIAN_RETENTION_DAYS` env var on first boot; thereafter changed via CLI). A maintenance APScheduler job runs the sweep daily. `HistorianService` subscribes to `SETTINGS_UPDATED` and reloads the value when `historian_retention_days` appears in `changed_keys`.

### Single-Writer Constraint

`esio-edge-core` owns the DuckDB file exclusively — `HistorianService` is the only writer. The DuckDB file never leaves the core container. The reporter sidecar does not touch it.

### esio-spb-bridge — PendingStore (SQLite)

All SpB messages enter the PendingStore immediately on receipt from esio-edge-core. Drained **FIFO by sequence number** — SpB protocol requires BIRTH before DATA; sequence number enforces this regardless of clock skew.

```sql
CREATE TABLE pending_messages (
    id         TEXT PRIMARY KEY,
    sequence   INTEGER NOT NULL,    -- monotonic, never reused — ordering guarantee
    msg_type   TEXT NOT NULL,       -- NBIRTH, DBIRTH, NDATA, DDATA, NDEATH, DDEATH
    topic      TEXT NOT NULL,       -- SpB MQTT topic
    payload    BLOB NOT NULL,       -- Serialized SpB protobuf
    created_at TEXT NOT NULL,
    attempts   INTEGER DEFAULT 0
);
```

FIFO drain:
```sql
SELECT * FROM pending_messages ORDER BY sequence ASC LIMIT 100
```

Records deleted only after confirmed QoS 1 MQTT ACK. The sequence number is the bridge's internal counter — it is not the SpB sequence number (which is managed separately per the SpB spec).

---

## Birth API — esio-edge-core

The bridge calls these endpoints to construct SpB BIRTH payloads. Response structure mirrors the `Metadata` model from es-gateway exactly.

**`GET /api/v1/birth/node`** — returns all sources with their tags and last known values:
```json
{
  "sources": [
    {
      "name": "HVAC_UNIT_01",
      "alias": "hvac_1",
      "channel": "modbus_tcp",
      "tags": [
        {
          "id": 1,
          "key": "uuid...",
          "name": "SupplyAirTemp",
          "type": "32float",
          "engunit": "F",
          "spb_alias": 1,
          "value": 72.4,          ← latest DuckDB row; defaultValue if never read
          "collected": 1716000000000
        }
      ]
    }
  ]
}
```

**`GET /api/v1/birth/device/{source_name}`** — same structure, single source only.

Last known value resolution: query DuckDB `SELECT cooked FROM measurements WHERE source_id=? AND tag_id=? ORDER BY collected DESC LIMIT 1`. If no row exists, use `tag.defaultValue` from SQLite config.

---

## Docker Compose Topology

```yaml
networks:
  esio-core:      # internal only — core + sidecars communicate here
    internal: true
  esio-external:  # outbound — sidecars reach cloud MQTT broker + ZMQ proxy

services:
  esio-edge-core:
    networks: [esio-core]
    volumes:
      - sqlite_data:/data          # SQLite config DB (persisted)
      - duckdb_data:/data          # DuckDB historian (persisted)
    env_file: .env

  esio-spb-bridge:
    networks: [esio-core, esio-external]
    volumes:
      - pending_data:/data         # SQLite PendingStore (persisted)
    env_file: .env
    depends_on:
      esio-edge-core:
        condition: service_healthy

  esio-edge-registration:
    networks: [esio-core, esio-external]
    env_file: .env
    depends_on:
      esio-edge-core:
        condition: service_healthy

  mosquitto:
    networks: [esio-core]          # edge MQTT broker — IoT field devices publish here
    # no auth — dev/test use only
    env_file: .env
```

**Single `.env` file** shared across all services. Contains **bootstrap defaults only** — once esio-edge-core has run and created the `NodeSettings` row, operational settings (MQTT host/port/auth, ZMQ proxy address, SpB identity, retention) are read from SQLite, not from `.env`. The `.env` file drives first-boot only and documents the initial state for new deployments.

**No auth** between sidecars and esio-edge-core — Docker network boundary is the security perimeter.

**Two MQTT brokers, two distinct roles:**

| Broker | Location | Who connects | Purpose |
|--------|----------|-------------|---------|
| **Mosquitto** (in docker-compose) | Edge — `esio-core` network | `IoTProcessor` (subscriber) | Edge-local broker; IoT field devices publish sensor data here |
| **Cloud MQTT broker** | Cloud-hosted | `esio-spb-bridge` (publisher + subscriber) | SpB data plane; receives NBIRTH/NDATA/DDATA; delivers NCMD/DCMD |

`esio-spb-bridge` never touches the local Mosquitto instance. It connects outward to the cloud MQTT broker via `SPB_MQTT_HOST` / `SPB_MQTT_PORT` env vars. The cloud MQTT broker is an external service managed by the esio cloud platform — not deployed here.

---

## Testing Strategy

### Phase 1 — esio-edge-core (standalone)
- SQLite: in-memory for unit tests, volume-mounted for integration
- DuckDB: temp file for unit tests, volume-mounted for integration
- `MockProcessor` registered as the only processor type in test fixtures
- APScheduler jobs triggered manually in tests (disable autostart, call job functions directly)
- EventBus tested by asserting subscriber call counts / payloads

### Phase 2 — esio-spb-bridge
- Mosquitto (no auth) in `docker-compose.test.yml` — used as both edge broker and stand-in for cloud broker during tests
- PendingStore: temp SQLite file per test
- Mock `POST /api/v1/publish` calls to verify FIFO ordering and sequence numbering
- NCMD/DCMD round-trip: publish DCMD to mosquitto → assert esio-edge-core write endpoint called

### Phase 3 — esio-edge-registration
- Mock ZMQ ROUTER server in test fixtures
- Assert REGISTER + heartbeat messages sent on connect
- Assert CLI commands forwarded to esio-edge-core HTTP and responses returned

### Integration (all phases)
- `docker-compose.test.yml`: all three services + mosquitto + seed data loaded
- IoT device simulator: simple Python script publishes MQTT messages to mosquitto → verifies end-to-end scan → historian → SpB publish cycle
- HVAC seed loaded before integration tests run

---

## Seed Data

The development seed mirrors the **HVAC unit** defined in the cloud platform seed at `/Users/hank/Development/esio/scripts/seed_dev.py`. Edge and cloud must agree on source names, tag names, and SpB aliases so that published metrics are correctly matched by `esio-protocol-handler`.

Edge seed script: `scripts/seed_dev.py` within esio-edge-core. Run via:
```bash
uv run python scripts/seed_dev.py
```

Or via main.py flag: `python main.py --seed` for docker startup convenience.

The seed creates the minimum configuration for a working HVAC unit:
- One MockProcessor (for dev without real hardware)
- One Channel bound to the mock processor
- One Source (the HVAC unit) with tags matching the cloud seed
- Tags include SpB aliases pre-assigned (matching cloud expectations)

---

## Phased Implementation Plan

| Phase | Repo | Deliverable | Test Gate |
|-------|------|-------------|-----------|
| 1 | esio-edge-core | Config CRUD API, MockProcessor, APScheduler, EventBus, HistorianService, ReportService, Birth API | All unit + integration tests pass; standalone docker-compose with seed data |
| 2 | esio-spb-bridge | PendingStore, FIFO drain, NBIRTH/DBIRTH/NDATA/DDATA, NCMD/DCMD handling | SpB publish round-trip with mosquitto; write-verify-publish cycle |
| 3 | esio-edge-registration | ZMQ DEALER, CurveZMQ, registration, heartbeat, CLI command forwarding | Mock ZMQ server tests; CLI commands reach esio-edge-core |
| 4 | esio-proxy | Cloud ZMQ ROUTER, WebSocket terminal, session lock, role gating | Lives in `../esio`; not in this workspace |
| 5 | Real processors | ModbusTCP, ModbusSerial, IoT (MQTT via mosquitto) | Hardware-in-the-loop or Modbus simulator |

Do not begin a phase until the previous phase's test gate passes.

---

## Dependency Injection Rules

All DI flows through two files — never instantiate services directly in routes.

**`core/depends.py`** — process-lifetime singletons (Redis, session factory):
```python
@cache
def get_session_manager() -> SessionManager: ...
```

**`depends.py`** — per-request services and context extractors:
```python
def get_device_service(
    session: AsyncSession = Depends(get_db_session),
    tenant_id: str = Depends(get_tenant_id),
) -> DeviceService:
    return DeviceService(session=session, tenant_id=tenant_id)
```

Routes declare all dependencies via `Depends()` — nothing else.

---

## Configuration Rules

All environment variables are declared in `core/config.py` as fields on the `Settings(BaseSettings)` class. Never call `os.getenv()` anywhere else in the codebase. Services receive configuration values injected through `depends.py`.

```python
class Settings(BaseSettings):
    app_db_url: Optional[str] = None
    historian_db_url: Optional[str] = None
    ...
    model_config = SettingsConfigDict(env_file='.env', case_sensitive=False, extra='ignore')

def get_settings() -> Settings:
    return Settings()
```

---

## Service and Route Patterns

**Services** — pure business logic, no HTTP concerns:
- Constructor-injected (session, config values, other services)
- All methods `async`
- Never return ORM entities — always transform to view models via `transformers/`
- Exceptions bubble up; do not catch inside services

**Routes** — thin HTTP adapters only:
- Call one service method, return result or raise `HTTPException`
- Use `Depends()` for all injected context
- No SQL, no direct ORM, no business logic

**Entity/View model split**:
- `entity_models.py`: SQLModel ORM, UTC timestamps, never returned from routes
- `view_models.py`: Pydantic, client-timezone datetimes, named `<Entity>` (read) and `<Entity>Model` (write)
- `transformers/`: convert between the two, handle timezone conversion

---

## Docker

Every service is containerized. Follow the multi-stage `uv`-based Dockerfile from the template:
1. **Builder stage**: `uv sync --frozen --no-dev` compiles bytecode into `.venv`
2. **Runtime stage**: copies `.venv` + source, sets `PATH`, runs `python main.py`

`esio-edge-core` has **no external network access** — it is Docker-internal only. The sidecars (`esio-edge-registration`, `esio-spb-bridge`) handle all outbound cloud communication.

---

## Development Commands

Commands apply within each individual project repo (e.g. `esio-edge-core/`):

```bash
# Install dependencies
uv sync

# Run the service (development)
uv run python src/main.py --migrate

# Run the service with a fresh database
uv run python src/main.py --recreate

# Run all tests
uv run pytest

# Run a single test file
uv run pytest tests/test_device_service.py

# Run a single test by name
uv run pytest tests/test_device_service.py::test_create_device

# Lint
uv run ruff check src/

# Type check
uv run mypy src/
```

---

## Key Architectural Decisions

- **Two independent communication planes** — ZeroMQ (control: config, CLI, registration) and Sparkplug B over MQTT (data: metric publishing, NCMD/DCMD control). They never share a channel. Neither sidecar knows about the other.
- **Internal bus replaced by DI + EventBus** — `es-gateway` uses ZeroMQ for inter-service messaging. `esio-edge-core` replaces this with FastAPI DI, APScheduler (publisher only), and the asyncio EventBus. No ZMQ inside esio-edge-core.
- **MQTT has two distinct roles** — inside `IoTProcessor` for reading field device data (internal); inside `esio-spb-bridge` for SpB publishing to the cloud (external). These are separate MQTT clients with separate brokers.
- **Historian is pure time-series** — no delivery tracking in DuckDB. Delivery state lives in the reporter's SQLite PendingStore. Historian is bounded by a time-based retention policy only.
- **Sidecar isolation** — the core service has zero knowledge of the cloud. Registration and reporting are fully decoupled sidecars that speak to core via its Docker-internal HTTP API.
- **Processor interface is fixed** — `open / close / shutdown / read / write / control`. All processor implementations must satisfy this contract. Factory + list pattern enables runtime swapping without service restart.
- **Configuration drives everything** — no hardcoded device addresses; all connection details flow through channels → protocols → drivers resolved from configuration at startup and on config-change events.
- **SOLID throughout** — dependency injection in `depends.py`, single responsibility per service class, open/closed via processor driver interface, exceptions caught only at the outermost layer (middleware).
- **Python first, Rust later** — full Python implementation and testing is Phase 1. Rust reimplementation is Phase 2, beginning with processor drivers via PyO3, then a full core rewrite in axum + sqlx + tokio. See the Rust Migration section below.

---

## Cloud Terminal Access (esio-edge-registration)

The registration sidecar provides a WebSocket-based terminal in the cloud UI for remote command access to edge devices. Architecture summary:

- **Edge always connects outward** — the edge DEALER socket connects to the cloud ROUTER. No inbound firewall holes required on the edge side, ever.
- **CurveZMQ security** — mutual authentication via Curve25519 keypairs. Edge generates its keypair on first boot (persisted to disk). Cloud's public key is embedded at provisioning. The cloud ZAP handler rejects any unregistered public key.
- **Existing ZMQ message envelope** — all messages use the established `{trxid, topic, payload, mtype, timestamp}` structure from `es-gateway`.
- **WebSocket terminal** — cloud UI embeds a terminal widget (e.g. xterm.js) connected via WebSocket to a cloud-side gateway that parses commands, gates by role, translates to ZMQ messages, and formats responses as text.
- **Command authorization at the cloud gateway** — roles (`viewer`, `operator`, `engineer`, `admin`) determine permitted `{domain, resource, action}` triples. The edge sidecar never sees unauthorized commands; it trusts anything arriving through the authenticated ZMQ channel.
- **`help` is always local** — `help` and `help <domain>` are served by the cloud gateway from a static registry and never touch ZMQ. They work even when the edge device is offline.

### Single-Session Lock Per Device

**Only one terminal session is permitted per edge device at a time.** This is a deliberate safety decision, not a simplification: field hardware devices are physical equipment that was not designed to handle concurrent users. Allowing multiple simultaneous sessions risks conflicting configuration changes or simultaneous writes to hardware that cannot safely handle them.

The cloud WebSocket gateway enforces this via a session registry:
```python
{
  device_id: {
    "user_id":       str,
    "user_name":     str,
    "connected_at":  datetime,
    "last_activity": datetime,
    "session_id":    str        # tied to the WebSocket handle
  }
}
```

**On connection attempt while locked** — the gateway rejects the upgrade and returns who holds the session and when they were last active.

**Idle timeout** — a background sweep runs every 30 seconds. Sessions idle longer than the configured threshold receive a warning; if still inactive, the session is closed and the lock released. Threshold is configurable, not hardcoded.

**Admin force-disconnect** — `admin` role users attempting to connect to a locked device are offered a force-disconnect option. The current session owner receives a notification (`Session ended by admin: <name>`) before their WebSocket is closed.

**Clean exit** — `exit` or `quit` at the prompt releases the lock immediately.

---

## Rust Migration (Phase 2)

**Do not begin until the Python implementation is complete and tested.** The architecture as designed is already Rust-shaped — the interfaces we define in Python are the migration contract. Rust fills in those same contracts in a different language; it is not a redesign.

### Why the Architecture Maps Cleanly

The design decisions made for Python — processor trait interface, event bus pub/sub, stateless config API, dependency injection via a single state object — are all idiomatic Rust patterns. We arrived at them through good design, not by planning for Rust specifically.

### Migration Phases

**Phase 2a — PyO3 processors**: Rewrite performance-critical or high-frequency processors in Rust, expose to the Python service layer via PyO3. The Python `ProcessorFactory` loads them identically to pure-Python processors — the service layer cannot tell the difference. Start with `HighVolumeProcessor` implementations where GIL contention is the bottleneck.

**Phase 2b — Full core rewrite**: Rewrite `esio-edge-core` in axum + sqlx + tokio. The HTTP API surface, event topic names, payload schemas, and processor interface contract are unchanged. Sidecars do not notice. Both databases migrate cleanly: SQLite config store via `sqlx` SQLite driver (Alembic schemas are plain SQL), DuckDB historian via `duckdb-rs` (same file, same schema, same queries — no data migration).

### Interface Mappings

| Python | Rust |
|--------|------|
| FastAPI | axum |
| SQLModel / SQLAlchemy async | sqlx |
| Pydantic `BaseModel` | serde + derive macros |
| Pydantic `BaseSettings` | dotenvy + serde |
| asyncio `EventBus` | `tokio::sync::broadcast` |
| APScheduler | tokio-cron-scheduler |
| `asyncio.create_task` | `tokio::spawn` |
| `depends.py` singletons | `Arc<AppState>` |
| ABC / abstract base class | `trait` |
| `importlib` processor factory | fn pointer registry |
| `threading.Thread` (processor) | `std::thread` or `tokio::spawn` |
| `collections.deque` (HighVolume buffer) | `VecDeque` + `Arc<Mutex<>>` or crossbeam |
| paho-mqtt (IoT processor) | rumqttc |
| pymodbus | tokio-modbus |
| ZeroMQ (sidecar) | tmq (tokio ZMQ bindings) |
| Python exceptions | `Result<T, E>` + thiserror |

### Key Translation Notes

**Processor trait** — maps directly to a Rust `trait` with `Send + Sync`. The compiler enforces thread safety that the Python `ThreadedProcessorDelegate` enforces manually at runtime.

**EventBus** — `tokio::sync::broadcast::channel`. Publish is non-blocking (`sender.send(event)`). Each subscriber calls `sender.subscribe()` to get a `Receiver` and processes events in a `tokio::spawn` task. The Event type becomes an enum — the compiler exhaustively checks that all variants are handled by each subscriber.

**ProcessorFactory** — Python uses `importlib.import_module()` for dynamic loading; Rust has no safe equivalent. Replace with a fn pointer registry: each processor type registers a constructor function (`fn(&Value) -> Result<Box<dyn Processor>>`) at startup in `main.rs`. `Box<dyn Processor>` is trait object dispatch — the Rust equivalent of duck typing on the processor interface.

**HighVolumeProcessor** — the Python GIL is a real constraint at high sample rates; the sampling thread and the drain call cannot run truly in parallel. Rust eliminates this entirely. The sampling thread runs at OS-thread priority with no interpreter overhead. `crossbeam` lock-free queues can replace `Arc<Mutex<VecDeque>>` if contention is measurable at the target sample rate.

**Error handling** — Python's asyncio `create_task` silently swallows exceptions unless explicitly checked. Rust `Result<T, E>` is explicit at every boundary; a processor `read()` failure is a compile-time-visible `Err` that the subscriber must handle. This closes an entire class of silent failures common in the Python event bus.
