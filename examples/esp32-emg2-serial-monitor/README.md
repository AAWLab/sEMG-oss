# ESP32 EMG2 Serial Monitor Example

This example reads an AAW Lab sEMG Flex analog output with a classic ESP32 ADC pin and streams binary `EMG2` v2 packets for the AAW web serial monitor.

Use this when you want the browser console to show a live waveform instead of Teleplot text output.

## Default Pin

The sketch uses `GPIO34` by default. It is an input-only ADC pin on many classic ESP32 development boards.

If your board does not expose `GPIO34`, change `SEMG_FLEX_ADC_PIN` in the sketch to another ADC-capable input pin.

## Wiring

| sEMG Flex | ESP32 |
| --- | --- |
| `OUT` | `GPIO34` |
| `GND` | `GND` |
| `VCC` | `5V` or specified module supply |

Use a safe isolated supply for human-connected tests. Battery power is recommended.

## Serial Output

- Baud rate: `921600`
- Sample rate: `1000 Hz`
- Packet format: binary `EMG2` v2 data packets
- Sample unit: signed `int16` millivolts

Data packet layout, little-endian:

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

Open the AAW web serial monitor, connect to the ESP32 serial port, and select the default monitor view.

For a minimal Web Serial decoder, see [`../decoder-web/minimal.html`](../decoder-web/minimal.html).

Battery packets are optional. This wired ESP32 example only sends data packets.

## Notes

- ESP32 internal ADC is convenient for quick validation but not precision instrumentation.
- Use an external ADC for more stable and repeatable EMG acquisition.
- This example targets common classic ESP32 boards. ESP32-S3 boards may need a different ADC pin.
