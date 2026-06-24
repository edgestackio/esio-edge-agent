# Modbus PLC Example

Connect a Modbus TCP device — a PLC, RTU, or any Modbus-enabled sensor — and publish its tag values as SparkPlug B DDATA messages.

This example configures:
- One **Modbus driver** (connection settings)
- One **channel** (logical grouping tied to the driver)
- One **source** (a physical device on the channel)
- Four **tags** (holding register reads)

## Prerequisites

- Stack running: `docker compose up -d` from the repo root
- A Modbus TCP device reachable from the edge host, **or** the built-in Modbus simulator (already running at `modbus-simulator:502` inside Docker)

## Apply via CLI

```bash
./bin/prompt.sh
```

```
# 1. Register the driver
> config driver define
  name: modbus-plc-01
  type: modbus
  host: 192.168.1.100    # replace with your device IP
  port: 502
  unit_id: 1

# 2. Create a channel (links driver → scan schedule)
> config channel define
  name: plc-channel
  driver: modbus-plc-01
  scan_rate: 5            # seconds between reads
  report_rate: 5          # seconds between cloud publishes

# 3. Define the source (the device on this channel)
> config source define
  name: PUMP_STATION_01
  channel: plc-channel
  description: Main pump station

# 4. Add tags
> config tag define  --source PUMP_STATION_01
  name: InletPressure
  address: 40001
  data_type: float32
  unit: psi

> config tag define  --source PUMP_STATION_01
  name: OutletPressure
  address: 40002
  data_type: float32
  unit: psi

> config tag define  --source PUMP_STATION_01
  name: FlowRate
  address: 40003
  data_type: float32
  unit: gpm

> config tag define  --source PUMP_STATION_01
  name: MotorCurrent
  address: 40004
  data_type: float32
  unit: A
```

## Apply via REST API

You can also POST configurations directly if you're automating device onboarding:

```bash
BASE=http://localhost:8800   # esio-edge-core exposed port (add 8800:8000 to compose if needed)

# Driver
curl -X POST $BASE/api/v1/drivers -H "Content-Type: application/json" -d '{
  "name": "modbus-plc-01",
  "type": "modbus",
  "host": "192.168.1.100",
  "port": 502,
  "unit_id": 1
}'

# Channel
curl -X POST $BASE/api/v1/channels -H "Content-Type: application/json" -d '{
  "name": "plc-channel",
  "driver": "modbus-plc-01",
  "scan_rate": 5,
  "report_rate": 5
}'

# Source
curl -X POST $BASE/api/v1/sources -H "Content-Type: application/json" -d '{
  "name": "PUMP_STATION_01",
  "channel": "plc-channel",
  "description": "Main pump station"
}'

# Tags
for tag in \
  '{"name":"InletPressure","address":40001,"data_type":"float32","unit":"psi"}' \
  '{"name":"OutletPressure","address":40002,"data_type":"float32","unit":"psi"}' \
  '{"name":"FlowRate","address":40003,"data_type":"float32","unit":"gpm"}' \
  '{"name":"MotorCurrent","address":40004,"data_type":"float32","unit":"A"}'; do
  curl -X POST $BASE/api/v1/sources/PUMP_STATION_01/tags \
    -H "Content-Type: application/json" -d "$tag"
done
```

## SparkPlug B output

After configuration, the bridge publishes:

```
spBv1.0/{group_id}/DBIRTH/{node_id}/PUMP_STATION_01
  metrics:
    - InletPressure  (float)  psi
    - OutletPressure (float)  psi
    - FlowRate       (float)  gpm
    - MotorCurrent   (float)  A

spBv1.0/{group_id}/DDATA/{node_id}/PUMP_STATION_01   ← every 5 seconds
  metrics: [current readings]
```

## Using the simulator instead of real hardware

The built-in Modbus simulator is already running inside Docker at `modbus-simulator:502` on the `esio-core` network. Use that hostname in the driver definition if you don't have hardware available:

```
host: modbus-simulator
port: 502
```

The simulator registers are pre-loaded with HVAC values but will respond to any valid Modbus read request.
