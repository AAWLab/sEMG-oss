# STM32F103 EMG Example

Minimal STM32F103 example for reading the AAW Lab sEMG Flex analog `S` signal and optional `R` reference with ADC + DMA.

## Wiring

| sEMG Flex | STM32F103 |
| --- | --- |
| `5V` | `5V` or specified module supply |
| `G` | `GND` |
| `S` | `PA0 / ADC1_IN0` |
| `R` | `PA1 / ADC1_IN1` |

`R` is the reference voltage. Do not connect it to ground or leave it floating if the example reads reference.

Use a safe isolated supply for human-connected tests. Battery power is recommended.

## Serial Output

Default settings in `emg.h`:

- Baud rate: `921600`
- Sample rate: `1000 Hz`
- Output mode: Teleplot text

Teleplot output includes raw EMG, EMG voltage, reference voltage, and dropped sample count:

```text
>emg:2048
>emg_v:1.650
>ref_v:1.650
>dropped:0
```

## Files

- `main.c`: startup flow and main loop
- `emg.c`: ADC, DMA, timer, ring buffer, and serial output
- `emg.h`: sample rate, baud rate, and output mode config

This is a minimal source-only example. It does not include vendor libraries, Keil project files, or build outputs.
