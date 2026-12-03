# AAW sEMG Core BLE Direct Examples

This directory contains minimal BLE Direct examples for **AAW sEMG Core** devices.

They show how to:

- connect to an AAW sEMG Core device,
- subscribe to the BLE Direct data characteristic,
- decode raw EMG batches,
- decode IMU batches,
- decode battery/status packets,
- request a fresh status packet through the control characteristic.

These examples are intentionally small. They are reference integration code, not full monitor UIs.

## Product Compatibility

BLE Direct is intended for **AAW sEMG Core**.

For AAW sEMG Wireless, use the USB serial and BLE dongle examples in [`../aawlab-semg-wireless-python/`](../aawlab-semg-wireless-python/) instead. For other AAW Lab sEMG modules, use the analog examples or the `EMG2` serial examples.

## Files

- [`minimal.html`](minimal.html): browser Web Bluetooth decoder.
- [`read_core_ble_direct.py`](read_core_ble_direct.py): minimal Python / Bleak decoder.

## Browser example

Web Bluetooth requires Chrome or Edge on HTTPS or `localhost`.

From the repository root:

```bash
python3 -m http.server 8000
```

Open:

```text
http://localhost:8000/examples/aawlab-semg-core-ble-direct/minimal.html
```

Click **Connect AAW sEMG Core** and choose the device. The current reference firmware advertises as `AAWLab sEMG`.

## Python example

Install Bleak, then run:

```bash
python -m pip install bleak
python read_core_ble_direct.py
```

If multiple devices are nearby, connect by BLE address / UUID:

```bash
python read_core_ble_direct.py --address 80:53:E0:B2:42:2A
```

Add `--show-raw-samples` to print the first eight EMG samples from each RAW packet.

## BLE Service

```text
Service    9f9a0001-2e8f-4b70-9f5d-7c4d1c000001
DATA       9f9a0002-2e8f-4b70-9f5d-7c4d1c000001  notify, device -> host
CTRL       9f9a0003-2e8f-4b70-9f5d-7c4d1c000001  write, host -> device
```

Control commands used by this example:

```text
status   request a status packet
reset    reboot the device, not used by default
```

## Packet Types

All multi-byte fields are little-endian.

| Type | Value | Meaning |
| --- | --- | --- |
| RAW | `0x10` | Differential EMG samples, signed `int16` millivolts |
| IMU | `0x11` | Gyroscope + accelerometer samples |
| STATUS | `0x12` | Battery, MTU, sequence, and drop counters |

Common 20-byte RAW/IMU header:

| Offset | Type | Field |
| --- | --- | --- |
| 0 | `uint16` | magic `0xE3C3` |
| 2 | `uint8` | packet type |
| 3 | `uint8` | flags |
| 4 | `uint32` | sequence |
| 8 | `uint32` | first sample index |
| 12 | `uint32` | start timestamp in microseconds |
| 16 | `uint16` | sample rate Hz |
| 18 | `uint8` | sample count |
| 19 | `uint8` | device id |

RAW payload: `sample_count` little-endian signed `int16` values in millivolts.

IMU sample payload, repeated `sample_count` times, 14 bytes per sample:

| Field | Type | Unit |
| --- | --- | --- |
| `gx`, `gy`, `gz` | `int16` | multiply by `0.01750` for deg/s |
| `ax`, `ay`, `az` | `int16` | multiply by `0.000122` for g |
| `status` | `uint8` | sensor status byte |
| `reserved` | `uint8` | reserved |

Status packet is 30 bytes:

| Offset | Type | Field |
| --- | --- | --- |
| 0 | `uint16` | magic `0xE3C3` |
| 2 | `uint8` | type `0x12` |
| 3 | `uint8` | flags |
| 4 | `uint32` | uptime ms |
| 8 | `uint32` | raw sequence |
| 12 | `uint32` | IMU sequence |
| 16 | `uint32` | firmware raw notify drops |
| 20 | `uint32` | firmware IMU notify drops |
| 24 | `uint16` | battery millivolts |
| 26 | `uint16` | negotiated MTU |
| 28 | `uint8` | device id |
| 29 | `uint8` | reserved |

## Safety

AAW Lab sEMG examples are for education, research prototyping, and non-diagnostic experiments only. Do not use them for medical diagnosis, treatment, vital-sign monitoring, or safety-critical control.
