from __future__ import annotations

import argparse
import asyncio
import struct
import time


DEVICE_NAME = "AAWLAB-DONGLE"
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"  # notify, dongle -> host
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"  # write, host -> dongle

BLE_STATS = 0x01
BLE_FRAGMENT = 0x02
BLE_ENVELOPE = 0x03

MAGIC = b"EMG2"
VERSION = 2
TYPE_BATTERY = 5
BATTERY_LEN = 28


def parse_battery(packet: bytes) -> dict | None:
    if len(packet) != BATTERY_LEN or packet[:4] != MAGIC or packet[4] != VERSION or packet[5] != TYPE_BATTERY:
        return None
    (
        _magic,
        _version,
        _packet_type,
        device_id,
        battery_percent,
        network_id,
        sequence,
        uptime_ms,
        raw,
        adc_mv,
        battery_mv,
        power_mode,
        power_flags,
    ) = struct.unpack("<IBBBBIIIHHHBB", packet)
    return {
        "device_id": device_id,
        "network_id": network_id,
        "sequence": sequence,
        "uptime_ms": uptime_ms,
        "raw": raw,
        "adc_mv": adc_mv,
        "battery_mv": battery_mv,
        "battery_percent": battery_percent,
        "power_mode": power_mode,
        "power_flags": power_flags,
    }


class DongleBleParser:
    """Parse current AAWLAB-DONGLE BLE NUS notifications.

    Notification types:
      0x03: envelope, 10 bytes: dev, sequence, RMS mV, peak mV
      0x01: stats, 18 bytes: dev, rx, lost, last seq, BLE drops
      0x02: fragmented raw EMG2 packet, usually battery packets on current firmware
    """

    def __init__(self) -> None:
        self.fragments: dict[int, dict[int, bytes]] = {}
        self.expected_total: int | None = None

    def feed(self, data: bytes):
        if not data:
            return []
        packet_type = data[0]
        if packet_type == BLE_ENVELOPE and len(data) == 10:
            device_id = data[1]
            sequence, rms_mv, peak_mv = struct.unpack_from("<IHH", data, 2)
            return [
                {
                    "type": "envelope",
                    "device_id": device_id,
                    "sequence": sequence,
                    "rms_mv": rms_mv,
                    "peak_mv": peak_mv,
                }
            ]
        if packet_type == BLE_STATS and len(data) == 18:
            device_id = data[1]
            rx_packets, lost_packets, last_sequence, ble_drops = struct.unpack_from("<IIII", data, 2)
            return [
                {
                    "type": "stats",
                    "device_id": device_id,
                    "rx_packets": rx_packets,
                    "lost_packets": lost_packets,
                    "last_sequence": last_sequence,
                    "ble_drops": ble_drops,
                }
            ]
        if packet_type == BLE_FRAGMENT and len(data) >= 3:
            idx = data[1]
            total = data[2]
            self.expected_total = total
            self.fragments[idx] = bytes(data[3:])
            if len(self.fragments) == total:
                raw = b"".join(self.fragments[i] for i in range(total))
                self.fragments.clear()
                self.expected_total = None
                battery = parse_battery(raw)
                if battery is not None:
                    battery["type"] = "battery"
                    return [battery]
                return [{"type": "raw_packet", "length": len(raw), "hex": raw.hex()}]
        return []


async def find_device(name: str):
    from bleak import BleakScanner

    print(f"scanning for {name} ...")
    devices = await BleakScanner.discover(timeout=6.0)
    for dev in devices:
        if dev.name == name:
            return dev
    return None


async def main_async() -> None:
    ap = argparse.ArgumentParser(description="Read AAWLAB-DONGLE BLE envelope notifications")
    ap.add_argument("--address", help="BLE address/UUID. If omitted, scan by name.")
    ap.add_argument("--name", default=DEVICE_NAME)
    ap.add_argument("--status", action="store_true", help="Ask dongle to send stats immediately")
    args = ap.parse_args()

    try:
        from bleak import BleakClient
    except ImportError as exc:  # pragma: no cover - example dependency guard
        raise SystemExit("Install BLE support first: python -m pip install bleak") from exc

    target = args.address
    if target is None:
        dev = await find_device(args.name)
        if dev is None:
            raise SystemExit(f"Could not find BLE device named {args.name!r}")
        target = dev.address

    parser = DongleBleParser()

    def on_notify(_handle: int, data: bytearray) -> None:
        ts = time.strftime("%H:%M:%S")
        for event in parser.feed(bytes(data)):
            if event["type"] == "envelope":
                print(
                    f"{ts} ENV dev={event['device_id']} seq={event['sequence']} "
                    f"rms={event['rms_mv']}mV peak={event['peak_mv']}mV"
                )
            elif event["type"] == "stats":
                print(
                    f"{ts} STATS dev={event['device_id']} rx={event['rx_packets']} "
                    f"lost={event['lost_packets']} seq={event['last_sequence']} "
                    f"ble_drops={event['ble_drops']}"
                )
            elif event["type"] == "battery":
                print(
                    f"{ts} BAT dev={event['device_id']} {event['battery_mv']}mV "
                    f"{event['battery_percent']}% flags=0x{event['power_flags']:02x}"
                )
            else:
                print(f"{ts} RAW len={event['length']} {event['hex']}")

    async with BleakClient(target) as client:
        print(f"connected to {target}")
        await client.start_notify(NUS_TX, on_notify)
        if args.status:
            await client.write_gatt_char(NUS_RX, b"status", response=False)
        print("listening; press Ctrl+C to stop")
        while True:
            await asyncio.sleep(1)


def main() -> None:
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
