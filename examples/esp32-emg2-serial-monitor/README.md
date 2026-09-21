# ESP32 EMG2 Serial Monitor Example

This example reads an AAW Lab sEMG Flex analog output with a classic ESP32 ADC pin and streams binary `EMG2` packets for the AAW web serial monitor.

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
- Packet format: binary `EMG2` data packets
- Sample unit: signed `int16` millivolts

Open the AAW web serial monitor, connect to the ESP32 serial port, and select the default monitor view.

## Notes

- ESP32 internal ADC is convenient for quick validation but not precision instrumentation.
- Use an external ADC for more stable and repeatable EMG acquisition.
- This example targets common classic ESP32 boards. ESP32-S3 boards may need a different ADC pin.
