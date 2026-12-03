# Minimal EMG2 Web Decoder

This directory contains a minimal browser-side decoder for binary `EMG2` v2 serial packets.

Use this as reference code when implementing your own Web Serial monitor or when adapting another MCU board to the `EMG2` packet format.

## Files

- [`minimal.html`](minimal.html): standalone Web Serial page with selectable `921600` / `115200` baud, decodes data and battery packets, and prints the latest packet fields.

## Running

Web Serial requires Chrome or Edge on HTTPS or `localhost`. Use `921600` baud for [`../esp32-emg2-serial-monitor/`](../esp32-emg2-serial-monitor/) and `115200` baud for the AAW sEMG Wireless USB serial path.

From the repository root, serve the files locally, then open the page in the browser:

```bash
python3 -m http.server 8000
```

Open:

```text
http://localhost:8000/examples/decoder-web/minimal.html
```

## Data Packet Format

All multi-byte fields are little-endian.

| Offset | Type | Field |
| --- | --- | --- |
| 0 | `uint32` | magic, bytes `EMG2` |
| 4 | `uint8` | version, `2` |
| 5 | `uint8` | type, `4` for data |
| 6 | `uint8` | device ID |
| 7 | `uint8` | channel count, `1` |
| 8 | `uint32` | network ID |
| 12 | `uint32` | sequence number |
| 16 | `uint32` | first sample index |
| 20 | `uint16` | sample count |
| 22 | `uint16` | sample rate Hz |
| 24 | `uint16` | flags, bit 0 means samples are millivolts |
| 26 | `uint24` | dongle timestamp in us, `0xFFFFFF` when unsynced |
| 29 | `int16[]` | sample values |

A simple wired MCU example can set the 24-bit dongle timestamp to `0xFFFFFF`.

## Battery Packets

Battery packets are optional. A wired board only needs to send data packets for waveform display.

Optional battery packet layout:

| Offset | Type | Field |
| --- | --- | --- |
| 0 | `uint32` | magic, bytes `EMG2` |
| 4 | `uint8` | version, `2` |
| 5 | `uint8` | type, `5` for battery |
| 6 | `uint8` | device ID |
| 7 | `uint8` | battery percent |
| 8 | `uint32` | network ID |
| 12 | `uint32` | sequence number |
| 16 | `uint32` | uptime ms |
| 20 | `uint16` | raw battery ADC value |
| 22 | `uint16` | battery ADC millivolts |
| 24 | `uint16` | battery millivolts |
| 26 | `uint8` | power mode |
| 27 | `uint8` | power flags |
