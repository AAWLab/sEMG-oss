from __future__ import annotations

import argparse
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass
from statistics import median
from typing import Iterable

import serial
from serial.tools import list_ports


MAGIC = 0x32474D45
MAGIC_BYTES = struct.pack("<I", MAGIC)
VERSION_HEADER_LEN = {1: 26, 2: 29}
MIN_HEADER_LEN = min(VERSION_HEADER_LEN.values())
TYPE_DATA = 4
TYPE_BATTERY = 5
BATTERY_LEN = 28
FLAG_SAMPLE_MILLIVOLTS = 1 << 0

YDOTOOL_KEY_CODES = {
    "space": 57,
    "enter": 28,
    "up": 103,
    "down": 108,
    "left": 105,
    "right": 106,
}


@dataclass
class EmgPacket:
    device_id: int
    sample_rate_hz: int
    flags: int
    samples_mv: list[float]


class EmgParser:
    def __init__(self) -> None:
        self.buffer = bytearray()
        self.drops = 0
        self.skipped_bytes = 0

    def feed(self, chunk: bytes) -> list[EmgPacket]:
        self.buffer.extend(chunk)
        packets: list[EmgPacket] = []

        while len(self.buffer) >= MIN_HEADER_LEN:
            magic_at = self.buffer.find(MAGIC_BYTES)
            if magic_at < 0:
                keep = self.buffer[-3:]
                self.skipped_bytes += len(self.buffer) - len(keep)
                self.buffer[:] = keep
                break
            if magic_at > 0:
                self.skipped_bytes += magic_at
                del self.buffer[:magic_at]
                if len(self.buffer) < MIN_HEADER_LEN:
                    break

            version = self.buffer[4]
            packet_type = self.buffer[5]
            header_len = VERSION_HEADER_LEN.get(version)
            if header_len is None:
                del self.buffer[0]
                self.drops += 1
                continue

            if packet_type == TYPE_BATTERY:
                if len(self.buffer) < BATTERY_LEN:
                    break
                del self.buffer[:BATTERY_LEN]
                continue

            if packet_type != TYPE_DATA:
                del self.buffer[0]
                self.drops += 1
                continue

            device_id = self.buffer[6]
            channel_count = self.buffer[7]
            sample_count = struct.unpack_from("<H", self.buffer, 20)[0]
            sample_rate_hz = struct.unpack_from("<H", self.buffer, 22)[0]
            flags = struct.unpack_from("<H", self.buffer, 24)[0]
            if channel_count < 1 or sample_count < 1 or sample_count > 4096:
                del self.buffer[0]
                self.drops += 1
                continue

            packet_len = header_len + sample_count * channel_count * 2
            if len(self.buffer) < packet_len:
                break

            samples_mv: list[float] = []
            for i in range(sample_count):
                raw = struct.unpack_from("<h", self.buffer, header_len + i * channel_count * 2)[0]
                samples_mv.append(float(raw))

            packets.append(
                EmgPacket(
                    device_id=device_id,
                    sample_rate_hz=sample_rate_hz,
                    flags=flags,
                    samples_mv=samples_mv,
                )
            )
            del self.buffer[:packet_len]

        return packets


class BiquadNotch:
    def __init__(self, sample_rate_hz: float, notch_hz: float, q: float) -> None:
        self.z1 = 0.0
        self.z2 = 0.0
        w0 = 2.0 * math.pi * notch_hz / sample_rate_hz
        alpha = math.sin(w0) / (2.0 * q)
        cos_w0 = math.cos(w0)
        a0 = 1.0 + alpha
        self.b0 = 1.0 / a0
        self.b1 = -2.0 * cos_w0 / a0
        self.b2 = 1.0 / a0
        self.a1 = -2.0 * cos_w0 / a0
        self.a2 = (1.0 - alpha) / a0

    def process(self, x: float) -> float:
        y = self.b0 * x + self.z1
        self.z1 = self.b1 * x - self.a1 * y + self.z2
        self.z2 = self.b2 * x - self.a2 * y
        return y


class ActivationDetector:
    def __init__(
        self,
        rms_window_s: float,
        full_scale_mv: float,
        trigger_mv: float,
        release_mv: float,
        cooldown_s: float,
        baseline_s: float,
    ) -> None:
        self.rms_window_s = rms_window_s
        self.full_scale_mv = full_scale_mv
        self.trigger_mv = trigger_mv
        self.release_mv = release_mv
        self.cooldown_s = cooldown_s
        self.baseline_s = baseline_s
        self.samples: deque[float] = deque()
        self.baseline_values: list[float] = []
        self.baseline_mv = 0.0
        self.sample_rate_hz = 1000
        self.started_at = time.monotonic()
        self.last_fire_at = 0.0
        self.armed = True
        self.ready = False

    def update_sample_rate(self, sample_rate_hz: int) -> None:
        if sample_rate_hz > 0:
            self.sample_rate_hz = sample_rate_hz

    def add_samples(self, samples_mv: Iterable[float]) -> tuple[bool, float, float, float]:
        max_samples = max(8, int(self.sample_rate_hz * self.rms_window_s))
        for sample in samples_mv:
            self.samples.append(sample)
            while len(self.samples) > max_samples:
                self.samples.popleft()

        rms_mv = self._rms_mv()
        now = time.monotonic()
        if now - self.started_at < self.baseline_s:
            if len(self.samples) >= 2:
                self.baseline_values.append(rms_mv)
            self.baseline_mv = median(self.baseline_values) if self.baseline_values else 0.0
            return False, rms_mv, 0.0, self.baseline_mv

        if not self.ready:
            self.baseline_mv = median(self.baseline_values) if self.baseline_values else rms_mv
            self.ready = True

        activity_mv = max(0.0, rms_mv - self.baseline_mv)
        activation = min(1.0, activity_mv / self.full_scale_mv) if self.full_scale_mv > 0 else 0.0
        fired = False

        if self.armed and activity_mv >= self.trigger_mv and now - self.last_fire_at >= self.cooldown_s:
            fired = True
            self.armed = False
            self.last_fire_at = now
        elif not self.armed and activity_mv <= self.release_mv:
            self.armed = True

        return fired, rms_mv, activation, self.baseline_mv

    def _rms_mv(self) -> float:
        if len(self.samples) < 2:
            return 0.0
        mean = sum(self.samples) / len(self.samples)
        return math.sqrt(sum((x - mean) * (x - mean) for x in self.samples) / len(self.samples))


class KeySender:
    def press(self, key: str) -> bool:
        raise NotImplementedError


class DryRunKeySender(KeySender):
    def press(self, key: str) -> bool:
        return True


class XdotoolKeySender(KeySender):
    def press(self, key: str) -> bool:
        return run_key_command(["xdotool", "key", key])


class YdotoolKeySender(KeySender):
    def press(self, key: str) -> bool:
        code = YDOTOOL_KEY_CODES.get(key.lower())
        if code is None:
            raise SystemExit(f"ydotool backend does not know key {key!r}. Try --backend xdotool.")
        return run_key_command(["ydotool", "key", f"{code}:1", f"{code}:0"])


def run_key_command(command: list[str]) -> bool:
    result = subprocess.run(command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode == 0:
        return True
    message = result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}"
    print(f"key backend failed: {message}", file=sys.stderr)
    return False


def choose_key_sender(backend: str, dry_run: bool) -> tuple[KeySender, str]:
    if dry_run:
        return DryRunKeySender(), "dry-run"
    if backend == "auto" and os.environ.get("XDG_SESSION_TYPE") == "x11" and shutil.which("xdotool"):
        return XdotoolKeySender(), "xdotool"
    if backend in ("auto", "ydotool") and shutil.which("ydotool"):
        return YdotoolKeySender(), "ydotool"
    if backend in ("auto", "xdotool") and shutil.which("xdotool"):
        return XdotoolKeySender(), "xdotool"
    if backend == "auto":
        raise SystemExit("No keyboard backend found. Install ydotool/xdotool or run with --dry-run.")
    raise SystemExit(f"Keyboard backend {backend!r} is not installed.")


def choose_port(port: str | None) -> str:
    if port:
        return port
    ports = list(list_ports.comports())
    preferred = [p.device for p in ports if "ttyUSB" in p.device or "ttyACM" in p.device]
    if preferred:
        return preferred[0]
    if ports:
        return ports[0].device
    raise SystemExit("No serial port found. Use --port /dev/ttyUSB0.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Use AAW EMG serial activation as a Linux keyboard key.")
    parser.add_argument("--port", help="Serial port, e.g. /dev/ttyUSB0. Defaults to first ttyUSB/ttyACM.")
    parser.add_argument("--baud", type=int, default=921600, help="Serial baud rate. Default: 921600.")
    parser.add_argument("--key", default="space", help="Key to send. Default: space.")
    parser.add_argument("--backend", choices=("auto", "ydotool", "xdotool"), default="auto")
    parser.add_argument("--dry-run", action="store_true", help="Print activation but do not send keyboard events.")
    parser.add_argument("--baseline", type=float, default=2.0, help="Rest baseline calibration seconds. Default: 2.0.")
    parser.add_argument("--rms-window", type=float, default=0.25, help="RMS window seconds. Default: 0.25.")
    parser.add_argument("--trigger-mv", type=float, default=220.0, help="Fire when RMS-baseline exceeds this. Default: 220mV.")
    parser.add_argument("--release-mv", type=float, default=120.0, help="Re-arm when RMS-baseline falls below this. Default: 120mV.")
    parser.add_argument("--full-scale-mv", type=float, default=350.0, help="Activation display full scale. Default: 350mV.")
    parser.add_argument("--cooldown", type=float, default=0.25, help="Minimum seconds between key events. Default: 0.25.")
    parser.add_argument("--notch-hz", type=float, default=50.0, help="Notch frequency. Default: 50Hz.")
    parser.add_argument("--notch-q", type=float, default=30.0, help="Notch Q. Default: 30.")
    parser.add_argument("--no-notch", action="store_true", help="Disable notch filter.")
    parser.add_argument("--status-interval", type=float, default=0.2, help="Status print interval seconds. Default: 0.2.")
    parser.add_argument("--list-ports", action="store_true", help="List serial ports and exit.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.list_ports:
        for port in list_ports.comports():
            print(f"{port.device}\t{port.description}")
        return

    port = choose_port(args.port)
    key_sender, backend_name = choose_key_sender(args.backend, args.dry_run)
    detector = ActivationDetector(
        rms_window_s=args.rms_window,
        full_scale_mv=args.full_scale_mv,
        trigger_mv=args.trigger_mv,
        release_mv=args.release_mv,
        cooldown_s=args.cooldown,
        baseline_s=args.baseline,
    )
    parser = EmgParser()
    notch: BiquadNotch | None = None
    notch_rate_hz: int | None = None
    last_status_at = 0.0
    packet_count = 0
    sample_count = 0

    print(f"Opening {port} at {args.baud} baud. Keyboard backend: {backend_name}.")
    print(f"Calibrating rest baseline for {args.baseline:.1f}s. Keep muscle relaxed.")

    try:
        with serial.Serial(port, args.baud, timeout=0.1) as ser:
            while True:
                chunk = ser.read(4096)
                if not chunk:
                    continue
                for packet in parser.feed(chunk):
                    packet_count += 1
                    sample_count += len(packet.samples_mv)
                    detector.update_sample_rate(packet.sample_rate_hz)
                    if not args.no_notch and (notch is None or notch_rate_hz != packet.sample_rate_hz):
                        notch = BiquadNotch(packet.sample_rate_hz, args.notch_hz, args.notch_q)
                        notch_rate_hz = packet.sample_rate_hz
                    samples_mv = packet.samples_mv
                    if notch is not None and not args.no_notch:
                        samples_mv = [notch.process(x) for x in samples_mv]

                    fired, rms_mv, activation, baseline_mv = detector.add_samples(samples_mv)
                    if fired:
                        sent = key_sender.press(args.key)
                        suffix = f"-> {args.key.upper()}" if sent else f"-> KEY_FAILED({args.key.upper()})"
                        print(f"activation={activation:0.2f} rms={rms_mv:0.1f}mV baseline={baseline_mv:0.1f}mV {suffix}")

                    now = time.monotonic()
                    if now - last_status_at >= args.status_interval:
                        phase = "ready" if detector.ready else "calibrating"
                        activity_mv = max(0.0, rms_mv - baseline_mv)
                        print(
                            f"{phase} activation={activation:0.2f} "
                            f"activity={activity_mv:0.1f}mV rms={rms_mv:0.1f}mV "
                            f"baseline={baseline_mv:0.1f}mV packets={packet_count} samples={sample_count} "
                            f"drops={parser.drops} skipped={parser.skipped_bytes}",
                            flush=True,
                        )
                        last_status_at = now
    except KeyboardInterrupt:
        print("\nStopped.")
    except serial.SerialException as exc:
        raise SystemExit(f"Serial error: {exc}") from exc


if __name__ == "__main__":
    main()
