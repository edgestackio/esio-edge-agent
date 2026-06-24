# HVAC Demo

This example ships pre-configured in the repo. When you start the stack with `RUN_SEED=1`, it provisions a simulated HVAC unit with Modbus and BACnet data sources using the built-in device simulators.

## What's included

- **Modbus simulator** — holding registers mapped to HVAC operating values
- **BACnet simulator** — device ID 1001 with 7 analog/binary objects
- **Two data sources** configured in `esio-edge-core`:
  - `HVAC_UNIT_01` (Modbus): supply/return air temps, humidity, filter pressure
  - `HVAC_UNIT_01_BACNET` (BACnet): setpoint, fan speed, compressor state

## SparkPlug B topics published

```
spBv1.0/{group_id}/NBIRTH/{node_id}
spBv1.0/{group_id}/DBIRTH/{node_id}/HVAC_UNIT_01
spBv1.0/{group_id}/DBIRTH/{node_id}/HVAC_UNIT_01_BACNET
spBv1.0/{group_id}/DDATA/{node_id}/HVAC_UNIT_01      ← every scan interval
spBv1.0/{group_id}/DDATA/{node_id}/HVAC_UNIT_01_BACNET
```

`node_id` = first 8 characters of the device's `broker_key`, assigned during enrollment.

## Start the demo

```bash
# In .env: set RUN_SEED=1 (already the default)
docker compose up -d

# Verify sources are configured
./bin/prompt.sh
> config source list
```

## Tag reference

### Modbus source — `HVAC_UNIT_01`

| Tag | Register | Unit | Description |
|---|---|---|---|
| `SupplyAirTemp` | 40001 | °F | Supply air temperature |
| `ReturnAirTemp` | 40002 | °F | Return air temperature |
| `Humidity` | 40003 | %RH | Relative humidity |
| `FilterPressureDrop` | 40004 | inWC | Filter differential pressure |
| `Setpoint` | 40005 | °F | Cooling setpoint |
| `FanSpeed` | 40006 | RPM | Supply fan speed |

### BACnet source — `HVAC_UNIT_01_BACNET`

| Tag | Object | Type | Description |
|---|---|---|---|
| `SupplyAirTemp` | AI:1 | Analog Input | Supply air temperature |
| `ReturnAirTemp` | AI:2 | Analog Input | Return air temperature |
| `Humidity` | AI:3 | Analog Input | Relative humidity |
| `FilterPressureDrop` | AI:4 | Analog Input | Filter differential pressure |
| `Setpoint` | AO:1 | Analog Output | Cooling setpoint |
| `FanSpeed` | AO:2 | Analog Output | Supply fan speed |
| `CompressorOn` | BI:1 | Binary Input | Compressor run status |

## Observe the data

Subscribe to all SparkPlug B messages from within the Docker network:

```bash
docker exec esio-mosquitto mosquitto_sub -t "spBv1.0/#" -v
```
