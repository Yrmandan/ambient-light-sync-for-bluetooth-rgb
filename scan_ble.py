import asyncio
from bleak import BleakScanner

async def main():
    print("Scanning for Bluetooth LE devices (5 seconds)...")
    devices = await BleakScanner.discover(timeout=5.0, return_adv=True)
    print(f"\nFound {len(devices)} device(s):")
    for key, (device, adv) in devices.items():
        name = device.name or adv.local_name or "Unknown"
        services = adv.service_uuids or []
        print(f"Address: {device.address} | Name: {name} | RSSI: {adv.rssi} dBm | Services: {services}")

if __name__ == "__main__":
    asyncio.run(main())
