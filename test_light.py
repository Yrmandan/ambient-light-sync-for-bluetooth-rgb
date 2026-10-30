import asyncio
from bleak import BleakClient

TARGET_ADDRESS = "BE:37:0C:00:3F:54"

def make_color_packet(r, g, b):
    # ELK-BLEDOM / ELK-BLEDOB standard RGB command
    return bytearray([0x7E, 0x00, 0x05, 0x03, r, g, b, 0x00, 0xEF])

def make_turn_on_packet():
    # Power ON command
    return bytearray([0x7E, 0x04, 0x04, 0xF0, 0x00, 0x01, 0xFF, 0x00, 0xEF])

async def test_strip():
    print(f"Connecting to {TARGET_ADDRESS}...")
    async with BleakClient(TARGET_ADDRESS) as client:
        print(f"Connected: {client.is_connected}")

        # List services and find writable characteristic
        write_char = None
        for service in client.services:
            print(f"\n[Service] {service.uuid} ({service.description})")
            for char in service.characteristics:
                props = ", ".join(char.properties)
                print(f"  [Char] {char.uuid} ({props})")
                if "write-without-response" in char.properties or "write" in char.properties:
                    if "fff3" in char.uuid.lower() or "ffd9" in char.uuid.lower() or "ffe9" in char.uuid.lower():
                        write_char = char
        
        # Fallback if specific UUID not matched
        if not write_char:
            for service in client.services:
                for char in service.characteristics:
                    if "write-without-response" in char.properties or "write" in char.properties:
                        write_char = char
                        break
                if write_char:
                    break

        if not write_char:
            print("ERROR: No writable characteristic found!")
            return

        print(f"\nUsing characteristic for commands: {write_char.uuid}")
        
        # Turn ON
        print("Sending Turn ON command...")
        await client.write_gatt_char(write_char, make_turn_on_packet(), response=False)
        await asyncio.sleep(1)

        # Cycle Red, Green, Blue, Purple, White
        test_colors = [
            ("RED", 255, 0, 0),
            ("GREEN", 0, 255, 0),
            ("BLUE", 0, 0, 255),
            ("PURPLE", 200, 0, 255),
            ("WHITE", 255, 255, 255)
        ]

        for name, r, g, b in test_colors:
            print(f"Setting color -> {name} (R={r}, G={g}, B={b})")
            packet = make_color_packet(r, g, b)
            await client.write_gatt_char(write_char, packet, response=False)
            await asyncio.sleep(1.5)

        print("\nTest completed successfully!")

if __name__ == "__main__":
    asyncio.run(test_strip())
