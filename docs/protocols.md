# Protocols and Integration Paths

This document summarizes the protocol surfaces used by the examples in this repository.

## Product Mapping

| Product / path | Example | Transport | Best for |
| --- | --- | --- | --- |
| AAW sEMG Flex / analog output | `arduino-analog-teleplot`, `esp32-analog-teleplot`, `stm32f103-emg` | Analog voltage into your ADC | Simple MCU integration |
| AAW sEMG Wireless | `aawlab-semg-wireless-python/read_dongle_serial.py` | USB serial, `EMG2` v2 packets | Full-rate capture |
| AAW sEMG Wireless dongle | `aawlab-semg-wireless-python/read_dongle_ble.py` | BLE NUS envelope/status notifications | Dashboards and mobile live views |
| AAW sEMG Core | `aawlab-semg-core-ble-direct` | BLE Direct custom service | Web Bluetooth / Python BLE direct connection with RAW + IMU + STATUS |
| Custom wired MCU bridge | `esp32-emg2-serial-monitor`, `decoder-web` | USB serial, `EMG2` v2 packets | Connecting your own board to the AAW Web Serial monitor |

## EMG2 v2 Serial Packets

`EMG2` is the binary serial packet format used by the AAW sEMG Wireless USB serial full-rate path and by the wired MCU examples.

All multi-byte fields are little-endian.

### DATA Packet

| Offset | Type | Field |
| --- | --- | --- |
| 0 | `uint32` | magic, bytes `EMG2`, value `0x32474D45` |
| 4 | `uint8` | version, `2` |
| 5 | `uint8` | type, `4` for data |
| 6 | `uint8` | device ID |
| 7 | `uint8` | channel count |
| 8 | `uint32` | network ID |
| 12 | `uint32` | sequence number |
| 16 | `uint32` | first sample index |
| 20 | `uint16` | sample count |
| 22 | `uint16` | sample rate Hz |
| 24 | `uint16` | flags, bit 0 means samples are millivolts |
| 26 | `uint24` | timestamp in microseconds, `0xFFFFFF` when unsynced |
| 29 | `int16[]` | sample values |

### BATTERY Packet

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

See:

- [`../examples/esp32-emg2-serial-monitor/`](../examples/esp32-emg2-serial-monitor/)
- [`../examples/decoder-web/`](../examples/decoder-web/)
- [`../examples/aawlab-semg-wireless-python/`](../examples/aawlab-semg-wireless-python/)

## AAW sEMG Wireless BLE Dongle Notifications

The AAW sEMG Wireless dongle advertises as `AAWLAB-DONGLE` and uses Nordic UART Service (NUS):

```text
service   6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX notify 6e400003-b5a3-f393-e0a9-e50e24dcca9e
RX write  6e400002-b5a3-f393-e0a9-e50e24dcca9e
```

Notification payloads decoded by the Python example:

- Envelope: `[0x03][devId][seq u32 LE][rms u16 LE][peak u16 LE]` = 10 bytes.
- Stats: `[0x01][devId][rx u32 LE][lost u32 LE][lastSeq u32 LE][bleDrops u32 LE]` = 18 bytes.
- Fragment: `[0x02][fragIndex][fragTotal][payload...]`; join fragments by `fragIndex`.

See [`../examples/aawlab-semg-wireless-python/read_dongle_ble.py`](../examples/aawlab-semg-wireless-python/read_dongle_ble.py).

## AAW sEMG Core BLE Direct

BLE Direct is for **AAW sEMG Core**.

```text
Service    9f9a0001-2e8f-4b70-9f5d-7c4d1c000001
DATA       9f9a0002-2e8f-4b70-9f5d-7c4d1c000001  notify, device -> host
CTRL       9f9a0003-2e8f-4b70-9f5d-7c4d1c000001  write, host -> device
```

Packet types:

| Type | Value | Meaning |
| --- | --- | --- |
| RAW | `0x10` | Differential EMG samples, signed `int16` millivolts |
| IMU | `0x11` | Gyroscope + accelerometer samples |
| STATUS | `0x12` | Battery, MTU, sequence, and drop counters |

See [`../examples/aawlab-semg-core-ble-direct/`](../examples/aawlab-semg-core-ble-direct/).
