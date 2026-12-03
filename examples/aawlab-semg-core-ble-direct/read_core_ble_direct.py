from __future__ import annotations

import argparse
import asyncio
import struct
import time


# Product: AAW sEMG Core
# Current reference firmware advertises as "AAWLab sEMG".
DEFAULT_NAME = "AAWLab sEMG"

SERVICE_UUID = "9f9a0001-2e8f-4b70-9f5d-7c4d1c000001"
DATA_UUID = "9f9a0002-2e8f-4b70-9f5d-7c4d1c000001"  # notify, device -> host
CTRL_UUID = "9f9a0003-2e8f-4b70-9f5d-7c4d1c000001"  # write, host -> device

MAGIC = 0xE3C3
PKT_RAW = 0x10
PKT_IMU = 0x11
PKT_STATUS = 0x12
HEADER_LEN = 20
IMU_SAMPLE_LEN = 14
STATUS_LEN = 30

FLAG_REAL_IMU = 1 << 0
FLAG_CHARGING = 1 << 1
FLAG_ANALOG_OK = 1 << 2
FLAG_SAMPLE_MV = 1 << 3

GYRO_DPS_PER_LSB = 0.01750
ACCEL_G_PER_LSB = 0.000122


def flags_text(flags: int) -> str:
    names = []
    if flags & FLAG_REAL_IMU:
        names.append("real_imu")
    if flags & FLAG_CHARGING:
        names.append("charging")
    if flags & FLAG_ANALOG_OK:
        names.append("analog_ok")
    if flags & FLAG_SAMPLE_MV:
        names.append("sample_mV")
    return "|".join(names) if names else "none"


def rms(values: list[int]) -> float:
    if not values:
        return 0.0
    mean = sum(values) / len(values)
    return (sum((v - mean) * (v - mean) for v in values) / len(values)) ** 0.5


def decode_packet(data: bytes) -> dict | None:
    """Decode one AAW sEMG Core BLE Direct notification.

    Returns a dict for RAW / IMU / STATUS packets, or None for invalid data.
    This is intentionally small reference code, not a full data recorder.
    """
    if len(data) < HEADER_LEN:
        return None
    magic, pkt_type, flags = struct.unpack_from("<HBB", data, 0)
    if magic != MAGIC:
        return None

    if pkt_type == PKT_RAW:
        seq, first_index, start_us, sample_rate_hz, sample_count, device_id = struct.unpack_from("<IIIHBB", data, 4)
        packet_len = HEADER_LEN + sample_count * 2
        if sample_count < 1 or len(data) < packet_len:
            return None
        samples = list(struct.unpack_from(f"<{sample_count}h", data, HEADER_LEN))
        return {
            "type": "raw",
            "device_id": device_id,
            "sequence": seq,
            "first_sample_index": first_index,
            "start_us": start_us,
            "sample_rate_hz": sample_rate_hz,
            "flags": flags,
            "sample_count": sample_count,
            "min_mv": min(samples),
            "max_mv": max(samples),
            "rms_mv": rms(samples),
            "samples_mv": samples,
        }

    if pkt_type == PKT_IMU:
        seq, first_index, start_us, sample_rate_hz, sample_count, device_id = struct.unpack_from("<IIIHBB", data, 4)
        packet_len = HEADER_LEN + sample_count * IMU_SAMPLE_LEN
        if sample_count < 1 or len(data) < packet_len:
            return None
        samples = []
        for i in range(sample_count):
            off = HEADER_LEN + i * IMU_SAMPLE_LEN
            gx, gy, gz, ax, ay, az, status, reserved = struct.unpack_from("<hhhhhhBB", data, off)
            samples.append(
                {
                    "gx_dps": gx * GYRO_DPS_PER_LSB,
                    "gy_dps": gy * GYRO_DPS_PER_LSB,
                    "gz_dps": gz * GYRO_DPS_PER_LSB,
                    "ax_g": ax * ACCEL_G_PER_LSB,
                    "ay_g": ay * ACCEL_G_PER_LSB,
                    "az_g": az * ACCEL_G_PER_LSB,
                    "status": status,
                    "reserved": reserved,
                }
            )
        return {
            "type": "imu",
            "device_id": device_id,
            "sequence": seq,
            "first_sample_index": first_index,
            "start_us": start_us,
            "sample_rate_hz": sample_rate_hz,
            "flags": flags,
            "sample_count": sample_count,
            "samples": samples,
        }

    if pkt_type == PKT_STATUS:
        if len(data) < STATUS_LEN:
            return None
        (
            _magic,
            _pkt_type,
            flags,
            uptime_ms,
            raw_seq,
            imu_seq,
            raw_notify_drop,
            imu_notify_drop,
            battery_mv,
            mtu,
            device_id,
            _reserved,
        ) = struct.unpack_from("<HBBIIIIIHHBB", data, 0)
        return {
            "type": "status",
            "device_id": device_id,
            "flags": flags,
            "uptime_ms": uptime_ms,
            "raw_seq": raw_seq,
            "imu_seq": imu_seq,
            "raw_notify_drop": raw_notify_drop,
            "imu_notify_drop": imu_notify_drop,
            "battery_mv": battery_mv,
            "mtu": mtu,
        }

    return None


async def find_device(name: str):
    from bleak import BleakScanner

    print(f"scanning for {name!r} ...")
    devices = await BleakScanner.discover(timeout=6.0)
    for dev in devices:
        if dev.name == name:
            return dev
    return None


async def main_async() -> None:
    ap = argparse.ArgumentParser(description="Minimal AAW sEMG Core BLE Direct decoder")
    ap.add_argument("--address", help="BLE address/UUID. If omitted, scan by --name.")
    ap.add_argument("--name", default=DEFAULT_NAME, help="BLE advertised name to scan for")
    ap.add_argument("--show-raw-samples", action="store_true", help="Print the first 8 raw EMG samples from each RAW packet")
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

    def on_notify(_handle: int, payload: bytearray) -> None:
        event = decode_packet(bytes(payload))
        if event is None:
            return
        ts = time.strftime("%H:%M:%S")
        flag_str = flags_text(event["flags"])
        if event["type"] == "raw":
            suffix = ""
            if args.show_raw_samples:
                suffix = f" first8={event['samples_mv'][:8]}"
            print(
                f"{ts} RAW dev={event['device_id']} seq={event['sequence']} "
                f"n={event['sample_count']} fs={event['sample_rate_hz']}Hz "
                f"min={event['min_mv']}mV max={event['max_mv']}mV "
                f"rms={event['rms_mv']:.1f}mV flags={flag_str}{suffix}"
            )
        elif event["type"] == "imu":
            last = event["samples"][-1]
            print(
                f"{ts} IMU dev={event['device_id']} seq={event['sequence']} "
                f"n={event['sample_count']} fs={event['sample_rate_hz']}Hz flags={flag_str} "
                f"a=({last['ax_g']:.3f},{last['ay_g']:.3f},{last['az_g']:.3f})g "
                f"g=({last['gx_dps']:.1f},{last['gy_dps']:.1f},{last['gz_dps']:.1f})dps"
            )
        elif event["type"] == "status":
            print(
                f"{ts} STATUS dev={event['device_id']} battery={event['battery_mv']}mV "
                f"mtu={event['mtu']} rawSeq={event['raw_seq']} imuSeq={event['imu_seq']} "
                f"rawDrop={event['raw_notify_drop']} imuDrop={event['imu_notify_drop']} flags={flag_str}"
            )

    async with BleakClient(target) as client:
        print(f"connected to {target}")
        await client.start_notify(DATA_UUID, on_notify)
        try:
            await client.write_gatt_char(CTRL_UUID, b"status", response=False)
        except Exception as err:
            print(f"status command failed: {err}")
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
