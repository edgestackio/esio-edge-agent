#!/usr/bin/env python3
"""
Simple BACnet/IP device simulator for esio-edge-core testing.

Exposes a virtual HVAC device (device:1001) with the following objects:
  analogInput:1   - SupplyAirTemp (72.5°F)
  analogInput:2   - ReturnAirTemp (68.0°F)
  analogInput:3   - Humidity (45.0%RH)
  analogInput:4   - FilterPressureDrop (0.1 inH2O)
  analogValue:1   - Setpoint (70.0°F)
  analogValue:2   - FanSpeed (75.0%)
  binaryValue:1   - CompressorOn (True)

Usage:
  python bacnet_device.py [--address 0.0.0.0] [--device-id 1001]
"""
import asyncio
import signal
import sys
import argparse

from bacpypes3.ipv4.app import NormalApplication
from bacpypes3.local.device import DeviceObject
from bacpypes3.local.analog import AnalogInputObject, AnalogValueObject
from bacpypes3.local.binary import BinaryValueObject
from bacpypes3.pdu import Address


def make_app(local_address: str, device_id: int) -> NormalApplication:
    device = DeviceObject(
        objectIdentifier=f"device:{device_id}",
        objectName="HVAC-SIM",
        description="esio-edge BACnet HVAC Simulator",
        vendorIdentifier=999,
    )

    objects = [
        AnalogInputObject(
            objectIdentifier="analogInput:1",
            objectName="SupplyAirTemp",
            presentValue=72.5,
            units="degrees-fahrenheit",
            description="Supply Air Temperature",
        ),
        AnalogInputObject(
            objectIdentifier="analogInput:2",
            objectName="ReturnAirTemp",
            presentValue=68.0,
            units="degrees-fahrenheit",
            description="Return Air Temperature",
        ),
        AnalogInputObject(
            objectIdentifier="analogInput:3",
            objectName="Humidity",
            presentValue=45.0,
            units="percent",
            description="Space Humidity",
        ),
        AnalogInputObject(
            objectIdentifier="analogInput:4",
            objectName="FilterPressureDrop",
            presentValue=0.1,
            units="inches-of-water",
            description="Filter Pressure Drop",
        ),
        AnalogValueObject(
            objectIdentifier="analogValue:1",
            objectName="Setpoint",
            presentValue=70.0,
            units="degrees-fahrenheit",
            description="Temperature Setpoint",
        ),
        AnalogValueObject(
            objectIdentifier="analogValue:2",
            objectName="FanSpeed",
            presentValue=75.0,
            units="percent",
            description="Fan Speed",
        ),
        BinaryValueObject(
            objectIdentifier="binaryValue:1",
            objectName="CompressorOn",
            presentValue=True,
            description="Compressor Enable",
        ),
    ]

    app = NormalApplication(device, Address(local_address))
    for obj in objects:
        app.add_object(obj)

    return app


async def main(local_address: str, device_id: int) -> None:
    app = make_app(local_address, device_id)
    print(f"BACnet simulator started: device:{device_id} on {local_address}:47808", flush=True)
    print(f"Objects: analogInput:1-4, analogValue:1-2, binaryValue:1", flush=True)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    await stop.wait()
    app.close()
    print("BACnet simulator stopped.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BACnet HVAC Simulator")
    parser.add_argument("--address", default="0.0.0.0", help="Local IP address")
    parser.add_argument("--device-id", type=int, default=1001, help="BACnet device instance")
    args = parser.parse_args()
    asyncio.run(main(args.address, args.device_id))
