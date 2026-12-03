from __future__ import annotations

import argparse
import struct
import time


MAGIC = b"EMG2"
VERSION = 2
TYPE_DATA = 4
TYPE_BATTERY = 5
DATA_HEADER_LEN = 29
BATTERY_LEN = 28
MAX_PACKET_LEN = 250
FLAG_SAMPLE_MILLIVOLTS = 1 << 0
TIME_UNSYNCED = 0xFFFFFF


def u24_le(data: bytes) -> int:
    return data[0] | (data[1] << 8) | (data[2] << 16)


class DongleSerialParser:
    """Parse the C3 dongle USB stream.

    The dongle USB port contains both human-readable status lines and raw EMG2
    binary packets. This parser keeps the useful text and decodes EMG2 v2 DATA
    and BATTERY packets emitted by the current AAWLAB-DONGLE firmware.
    """

    def __init__(self) -> None:
        self.buf = bytearray()
        self.text_buf = ""

    def feed(self, data: bytes):
        self.buf.extend(data)
        while self.buf:
            magic_at = self.buf.find(MAGIC)
            if magic_at < 0:
                yield from self._consume_text_keep_suffix()
                return
            if magic_at > 0:
                yield from self._consume_text(magic_at)
            if len(self.buf) < 6:
                return
            version = self.buf[4]
            packet_type = self.buf[5]
            if version != VERSION:
                del self.buf[0]
                continue
            if packet_type == TYPE_BATTERY:
                if len(self.buf) < BATTERY_LEN:
                    return
                packet = bytes(self.buf[:BATTERY_LEN])
                del self.buf[:BATTERY_LEN]
                yield self._parse_battery(packet)
                continue
            if packet_type != TYPE_DATA:
                del self.buf[0]
                continue
            if len(self.buf) < DATA_HEADER_LEN:
                return
            header = bytes(self.buf[:DATA_HEADER_LEN])
            (
                _magic,
                _version,
                _packet_type,
                device_id,
                channel_count,
                network_id,
                sequence,
                first_sample_index,
                sample_count,
                sample_rate_hz,
                flags,
                dongle_time_bytes,
            ) = struct.unpack("<IBBBBIIIHHH3s", header)
            if channel_count != 1 or sample_count < 1 or sample_count > 100:
                del self.buf[0]
                continue
            packet_len = DATA_HEADER_LEN + sample_count * channel_count * 2
            if packet_len > MAX_PACKET_LEN:
                del self.buf[0]
                continue
            if len(self.buf) < packet_len:
                return
            packet = bytes(self.buf[:packet_len])
            del self.buf[:packet_len]
            samples = struct.unpack_from(f"<{sample_count}h", packet, DATA_HEADER_LEN)
            dongle_time_us = u24_le(dongle_time_bytes)
            yield {
                "type": "data",
                "device_id": device_id,
                "network_id": network_id,
                "sequence": sequence,
                "first_sample_index": first_sample_index,
                "sample_rate_hz": sample_rate_hz,
                "flags": flags,
                "units": "mV" if flags & FLAG_SAMPLE_MILLIVOLTS else "adc_counts",
                "dongle_time_us": None if dongle_time_us == TIME_UNSYNCED else dongle_time_us,
                "samples": samples,
            }

    def _consume_text_keep_suffix(self):
        keep = self._magic_prefix_suffix_len()
        text_len = len(self.buf) - keep
        if text_len > 0:
            yield from self._consume_text(text_len)

    def _magic_prefix_suffix_len(self) -> int:
        # Keep only bytes that could be the beginning of a split b"EMG2" magic.
        # Keeping an arbitrary 3-byte suffix corrupts normal text lines when a
        # serial read happens to end in the middle of a line.
        max_keep = min(len(MAGIC) - 1, len(self.buf))
        for keep in range(max_keep, 0, -1):
            if bytes(self.buf[-keep:]) == MAGIC[:keep]:
                return keep
        return 0

    def _consume_text(self, n: int):
        raw = bytes(self.buf[:n])
        del self.buf[:n]
        self.text_buf += raw.decode("ascii", errors="ignore").replace("\r", "\n")
        lines = self.text_buf.split("\n")
        self.text_buf = lines.pop() if lines else ""
        for line in lines:
            line = line.strip()
            if line:
                yield {"type": "status", "text": line}

    def _parse_battery(self, packet: bytes) -> dict:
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
            "type": "battery",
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


def main() -> None:
    ap = argparse.ArgumentParser(description="Read AAWLAB-DONGLE USB serial output")
    ap.add_argument("--port", required=True, help="Serial port, e.g. /dev/ttyACM0 or COM5")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--show-samples", action="store_true", help="Print full sample arrays")
    args = ap.parse_args()

    try:
        import serial
    except ImportError as exc:  # pragma: no cover - example dependency guard
        raise SystemExit("Install serial support first: python -m pip install pyserial") from exc

    parser = DongleSerialParser()
    with serial.Serial(args.port, args.baud, timeout=0.2) as ser:
        ser.reset_input_buffer()
        print(f"reading {args.port} @ {args.baud} ...")
        while True:
            for event in parser.feed(ser.read(4096)):
                ts = time.strftime("%H:%M:%S")
                if event["type"] == "status":
                    print(f"{ts} STATUS {event['text']}")
                elif event["type"] == "battery":
                    print(
                        f"{ts} BAT dev={event['device_id']} "
                        f"{event['battery_mv']}mV {event['battery_percent']}% "
                        f"flags=0x{event['power_flags']:02x}"
                    )
                elif event["type"] == "data":
                    samples = event["samples"]
                    suffix = f" samples={list(samples)}" if args.show_samples else ""
                    print(
                        f"{ts} DATA dev={event['device_id']} seq={event['sequence']} "
                        f"n={len(samples)} fs={event['sample_rate_hz']}Hz units={event['units']} "
                        f"min={min(samples)} max={max(samples)}{suffix}"
                    )


if __name__ == "__main__":
    main()
