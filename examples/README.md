# Examples

Ready-to-use configurations for common industrial edge scenarios.

| Example | Protocols | Description |
|---|---|---|
| [hvac-demo](hvac-demo/) | Modbus TCP, BACnet/IP | HVAC unit monitoring — ships with the repo's built-in simulators |
| [modbus-plc](modbus-plc/) | Modbus TCP | Connecting a real or simulated Modbus PLC — temperature and pressure tags |
| [custom-processor](custom-processor/) | HTTP, WebSocket | How to write your own processor — pull and push/buffer patterns explained |
| [custom-backend](custom-backend/) | — | Minimal Python skeleton for implementing your own cloud backend |

## Running an example

All examples assume the stack is running (`docker compose up -d` from the repo root). Use the CLI to apply the configuration:

```bash
./bin/prompt.sh
```

Or apply via the REST API directly — each example's `README.md` shows both methods.
